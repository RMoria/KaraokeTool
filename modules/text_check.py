"""Words held against the lyrics and the dictionaries (v1.0.78).

Shared by the karaoke CDs (:mod:`modules.cdg_glyphs`) and the karaoke
videos (:mod:`modules.video_on_original`): what one learns, the other
uses. The owner: "Gecheckt tegen internet tekst of woordenboeken (als
die ook dingen zoals thinkin') snappen" and "Geleerde lessen gaan ook
door naar de dingen van bijvoorbeeld karafun".

A word is *confirmed* when it is in the song's lyrics, in the word list
of its language (with the forms of its words,
:func:`modules.language_packs.expand`), or was read exactly on other
discs - also as a sung form: "thinkin'" is "thinking", "'cause" is
"because", "sooo" is "so", "na-na-na" is a sound, "don't" is "do" with
"n't". :func:`confirmed` says by what.

:func:`fix_words` puts right a word the text reader got almost right: a
word that is not confirmed and that is one letter from exactly one word
of the lyrics becomes that word.
"""
from __future__ import annotations

import re
from typing import Iterable, Sequence

#: Sung words and the word they stand for (lower case, no apostrophes at
#: the edges).
SUNG = {
    "cause": "because", "cos": "because", "cuz": "because",
    "coz": "because", "gonna": "going", "wanna": "want", "gotta": "got",
    "gimme": "give", "lemme": "let", "ya": "you", "yer": "your",
    "em": "them", "o": "of", "lil": "little", "til": "until",
    "till": "until", "tis": "it", "twas": "it", "aint": "ain't",
    "ain't": "is", "nothin": "nothing", "somethin": "something",
    "kinda": "kind", "sorta": "sort", "outta": "out", "dunno": "know",
    "y'all": "you", "c'mon": "come", "ma'am": "madam", "gon": "going",
    "tryna": "trying", "lovin": "loving", "goin": "going", "n": "and",
    "'n'": "and", "an'": "and",
}
#: Sounds sung for themselves, in every language.
SOUNDS = {
    "oh", "ooh", "oo", "ah", "aah", "aa", "yeah", "yea", "ye", "yay",
    "hey", "whoa", "woah", "wo", "woo", "na", "la", "da", "di", "do",
    "doo", "dum", "sha", "shoo", "ba", "bop", "mm", "mmm", "hmm", "hm",
    "uh", "huh", "ha", "hah", "eh", "ay", "ayy", "yo", "oi", "ole",
    "olé", "lalala", "nanana", "sha-la", "doo-wop", "ooo", "uhh", "ohh",
}
#: The endings of contractions.
ENDINGS = ("n't", "'s", "'ll", "'re", "'ve", "'d", "'m", "’s", "’ll",
           "’re", "’ve", "’d", "’m", "n’t")


#: v1.0.95: British -> American (and back), as regular expressions.
_SPELLINGS = (
    (r"is(e|es|ed|ing|ation)$", r"iz\1"), (r"iz(e|es|ed|ing|ation)$", r"is\1"),
    (r"our(s?)$", r"or\1"), (r"or(s?)$", r"our\1"),
    (r"yse(s|d)?$", r"yze\1"), (r"tre(s?)$", r"ter\1"),
    (r"ll(ed|ing)$", r"l\1"), (r"([^l])l(ed|ing)$", r"\1ll\2"),
)


def plain(word: str) -> str:
    """Lower case, without the punctuation around it (an apostrophe
    inside stays)."""
    text = str(word).lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"^[^\w']+|[^\w']+$", "", text)


def forms(word: str) -> list[str]:
    """The ways a sung word can be found in a word list, the word itself
    first."""
    first = plain(word)
    if not first:
        return []
    out = [first]

    def add(text: str) -> None:
        if text and text not in out:
            out.append(text)

    bare = first.strip("'")
    add(bare)
    # v1.0.95 (C.3, 27 October: 543 of the words left over in a sample of
    # 700 discs): a held sound written with dots ("ye.....ah", "o..n"), a
    # stutter ("b.b.baby"), and punctuation stuck to a quote ("here!''")
    add(re.sub(r"[^\w']+$", "", re.sub(r"^[^\w']+", "", bare)).strip("'"))
    if "." in bare:
        add(bare.replace(".", ""))
        add(re.sub(r"^(?:(\w)\.)+", "", bare))
    # v1.0.95: British and American spelling
    for text in list(out):
        for one, other in _SPELLINGS:
            if re.search(one, text):
                add(re.sub(one, other, text))
    # g dropped: thinkin' / thinkin -> thinking
    if bare.endswith("in"):
        add(bare + "g")
    # sung words, and contractions
    for text in list(out):
        if text in SUNG:
            add(SUNG[text])
        for ending in ENDINGS:
            if text.endswith(ending.replace("’", "'")) and \
                    len(text) > len(ending):
                add(text[:len(text) - len(ending)])
    # a letter held: sooo -> so, ooh -> oh
    for text in list(out):
        add(re.sub(r"(\w)\1{2,}", r"\1\1", text))
        add(re.sub(r"(\w)\1{2,}", r"\1", text))
    return out


def is_sound(word: str) -> bool:
    """"ooh", "na-na-na", "la la": a sound, not a word."""
    text = plain(word)
    if not text:
        return False
    parts = [part for part in re.split(r"[-\s]+", text) if part]
    return bool(parts) and all(
        re.sub(r"(\w)\1+", r"\1", part) in {re.sub(r"(\w)\1+", r"\1", s)
                                            for s in SOUNDS}
        or part in SOUNDS for part in parts)


def confirmed(word: str, lyrics: Iterable[str] = (),
              lexicon: Iterable[str] = (), known: Iterable[str] = ()
              ) -> str | None:
    """By what a word is confirmed: ``"lyrics"``, ``"lexicon"``,
    ``"discs"`` (read exactly on other discs) or ``"sound"``; ``None``
    when by nothing. A word with hyphens is confirmed when every part
    is. Numbers and punctuation alone need nothing."""
    text = plain(word)
    if not text or not re.search(r"[^\W\d_]", text):
        return "sound" if text or str(word).strip() else None
    if is_sound(text):
        return "sound"
    lyrics = lyrics if isinstance(lyrics, (set, frozenset)) else \
        {plain(w) for w in lyrics}
    for source, words in (("lyrics", lyrics), ("lexicon", lexicon),
                          ("discs", known)):
        if any(form in words for form in forms(text)):
            return source
    # v1.0.95: a censored word ("s*t", "ni**a") is the lyrics' word with
    # those letters
    if "*" in text and re.search(r"[^\W\d_]", text):
        pattern = re.compile("^" + re.sub(r"(?:\\\*)+", r"\\w+",
                                          re.escape(text)) + "$")
        if any(pattern.match(word) for word in lyrics):
            return "lyrics"
    parts = [part for part in text.split("-") if part]
    if len(parts) > 1:
        found = [confirmed(part, lyrics, lexicon, known) for part in parts]
        if all(found):
            return "lyrics" if "lyrics" in found else found[0]
    return None


def joined_pairs(words: Sequence[str]) -> set[str]:
    """v1.0.95: two words of the lyrics written as one on the disc
    ("offkey" for "off key" or "off-key")."""
    plains = [plain(word) for word in words]
    out = {a + b for a, b in zip(plains, plains[1:]) if a and b}
    out |= {word.replace("-", "") for word in plains if "-" in word}
    return out


def split_in_words(word: str, lyrics: Iterable[str],
                   most: int = 4) -> list[str] | None:
    """v1.0.95: a word the disc wrote without its spaces ("NEEDYOU")
    split into words of the lyrics, in the case it was written; ``None``
    when it does not split so (or is one word already)."""
    lyrics = lyrics if isinstance(lyrics, (set, frozenset)) else \
        {plain(w) for w in lyrics}
    letters = re.sub(r"[^\w']", "", str(word))
    low = letters.lower()
    if len(low) < 5 or low in lyrics:
        return None
    best: dict[int, list[str]] = {0: []}
    for end in range(1, len(low) + 1):
        for start in range(max(0, end - 20), end):
            if start in best and low[start:end] in lyrics and \
                    len(best[start]) < most and (
                        end not in best or
                        len(best[start]) + 1 < len(best[end])):
                best[end] = best[start] + [low[start:end]]
    parts = best.get(len(low))
    if not parts or len(parts) < 2 or any(len(p) < 2 and p not in ("a", "i")
                                          for p in parts):
        return None
    out, at = [], 0
    for part in parts:
        out.append(letters[at:at + len(part)])
        at += len(part)
    return out


class Seen:
    """Words counted (a Counter) that count from ``least`` on."""

    def __init__(self, counts, least: int = 1) -> None:
        self.counts = counts
        self.least = least

    def __contains__(self, word) -> bool:
        return self.counts.get(word, 0) >= self.least


def _one_apart(a: str, b: str) -> bool:
    """One letter changed, added or left out, or two swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        differ = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        # one letter changed, or two side by side swapped
        return len(differ) == 1 or (
            len(differ) == 2 and differ[1] == differ[0] + 1 and
            a[differ[0]] == b[differ[1]] and a[differ[1]] == b[differ[0]])
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def fix_words(words: Sequence[str], lyrics: Iterable[str],
              lexicon: Iterable[str] = ()) -> list[str]:
    """The words of a line read off a picture, a word the reader got
    almost right put right by the lyrics: not confirmed, and one letter
    from exactly one word of the lyrics."""
    pool = {}
    for word in lyrics:
        key = plain(word)
        if key and len(key) >= 3:
            pool.setdefault(key, re.sub(r"^\W+|\W+$", "", str(word)))
    lexicon = lexicon if isinstance(lexicon, (set, frozenset)) else \
        set(lexicon)
    out = []
    for word in words:
        key = plain(word)
        if len(key) < 3 or confirmed(key, set(pool), lexicon):
            out.append(word)
            continue
        near = [right for other, right in pool.items()
                if _one_apart(key, other)]
        if len(near) != 1:
            out.append(word)
            continue
        lead = re.match(r"^\W*", str(word)).group(0)
        tail = re.search(r"\W*$", str(word)).group(0)
        fixed = near[0]
        if str(word).strip(lead + tail).isupper():
            fixed = fixed.upper()
        out.append(lead + fixed + tail)
    return out


def fix_line(text: str, lyrics: Iterable[str],
             lexicon: Iterable[str] = ()) -> str:
    """:func:`fix_words` of one line of text."""
    return " ".join(fix_words(str(text).split(), list(lyrics), lexicon))


# ---------------------------------------------------------------------------
# v1.0.107: words read run together, split by how common their parts are
# (I2, after VideOCR's use of wordninja), and a line put right against the
# lyrics in steps (I3, after python-lyrics-transcriber)
# ---------------------------------------------------------------------------

#: What a part of a split costs when only the word list knows it (it is
#: counted as this many times rarer than the rarest word of the lyrics).
LEXICON_RARER = 4.0
#: Parts of one letter that are words.
ONE_LETTER = frozenset({"a", "i", "u", "o", "y", "e"})


def split_by_counts(word: str, counts, lexicon: Iterable[str] = (),
                    most: int = 4) -> list[str] | None:
    """I2 (the owner, 3 November): a word read without its spaces split
    into the most likely words - each part costs ``-log`` of how often it
    is (``counts``: the words of the song's lyrics, counted), a part only
    the word list (``lexicon``) knows costs more, and the split with the
    lowest total wins. ``None`` when the word is a word itself or does not
    split into known words."""
    import math

    letters = re.sub(r"[^\w']", "", str(word))
    low = letters.lower()
    lexicon = lexicon if isinstance(lexicon, (set, frozenset)) else \
        set(lexicon)
    if len(low) < 5 or counts.get(low) or low in lexicon:
        return None
    total = float(sum(counts.values()) or 1)
    rarest = min([c for c in counts.values() if c] or [1])
    floor = -math.log(rarest / (total * LEXICON_RARER))

    def cost(part: str) -> float | None:
        if len(part) < 2 and part not in ONE_LETTER:
            return None
        found = counts.get(part)
        if found:
            return -math.log(found / total)
        if part in lexicon:
            return floor
        return None

    best: dict[int, tuple[float, list[str]]] = {0: (0.0, [])}
    for end in range(1, len(low) + 1):
        for start in range(max(0, end - 20), end):
            if start not in best or len(best[start][1]) >= most:
                continue
            price = cost(low[start:end])
            if price is None:
                continue
            total_cost = best[start][0] + price
            if end not in best or total_cost < best[end][0]:
                best[end] = (total_cost, best[start][1] + [low[start:end]])
    parts = best.get(len(low), (0.0, []))[1]
    if len(parts) < 2:
        return None
    out, at = [], 0
    for part in parts:
        out.append(letters[at:at + len(part)])
        at += len(part)
    return out


def syllables(word: str) -> int:
    """How many syllables a written word has, roughly: groups of vowels
    (y counts as one between consonants), at least one."""
    text = plain(word)
    groups = re.findall(r"[aeiouyàáâäèéêëìíîïòóôöùúûüæøå]+", text)
    count = len(groups)
    if text.endswith("e") and count > 1 and not text.endswith(("le", "ee")):
        count -= 1          # English silent e: "make", "time"
    return max(1, count)


_PHONETIC: list = []


def _key(word: str) -> str:
    # v1.0.130: looked up once (the import stood in the way of every word)
    if not _PHONETIC:
        from .cluster import phonetic_key

        _PHONETIC.append(phonetic_key)
    return _PHONETIC[0](plain(word))



#: I3: a gap between the words that agree is put right by the lyrics' line
#: when it holds at most this many words.
GAP_MOST = 4
#: The lyrics' line a read line is held against agrees this much at least.
LINE_LEAST = 0.5


def _confirmed_by(word: str, lyrics: set, lexicon) -> bool:
    return bool(confirmed(word, lyrics, lexicon))


#: v1.0.160: a line whose letters agree this much is the lyrics' line,
#: however its words were split.
LINE_LETTERS = 0.9


def _best_line(tokens: Sequence[str], lyric_lines: Sequence[Sequence[str]]
               ) -> list[str] | None:
    from difflib import SequenceMatcher

    plains = [plain(t) for t in tokens]
    best, score = None, LINE_LEAST
    for line in lyric_lines:
        other = [plain(w) for w in line]
        if not other:
            continue
        found = SequenceMatcher(None, plains, other, autojunk=False).ratio()
        # v1.0.160 (golden set 31: "ta sensu alite"): a short line whose
        # words were split holds its letters all the same
        letters = SequenceMatcher(None, _bare("".join(plains)),
                                  _bare("".join(other)),
                                  autojunk=False).ratio()
        if letters >= LINE_LETTERS:
            found = max(found, letters)
        if found >= score:
            best, score = list(line), found
    return best


#: v1.0.112: the steps of :func:`correct_words`, each to be left out to
#: measure what it does (1.5.21); ``line`` is count, joined and syllables.
STEPS = ("repeat", "split", "letter", "sound", "line")

#: v1.0.125: a word with this many letters less than the lyrics' word at
#: its place, its letters in it in order ("dow" - "down"), is misread -
#: not the disc's or video's own spelling (a dropped "g" of "-ing", an
#: apostrophe and these pairs are).
SHORT_MOST = 2
SPELLINGS = ({"till", "til"}, {"ooh", "oh"}, {"cause", "because"},
             {"em", "them"}, {"til", "until"})


def same_spelling(read: str, lyric: str) -> bool:
    """v1.0.125: two words that are one word written another way (an
    apostrophe, "-in'" for "-ing", :data:`SPELLINGS`)."""
    read, lyric = read.replace("'", ""), lyric.replace("'", "")
    return read == lyric or {read, lyric} in SPELLINGS or \
        (read.endswith("in") and lyric == read + "g") or \
        (lyric.endswith("in") and read == lyric + "g")


def _bare(text: str) -> str:
    """v1.0.160 (golden set 31: the reader splits a word at a letter with
    an accent - "sensu alite" for "sensualité"): without apostrophes and
    accents."""
    import unicodedata

    text = unicodedata.normalize("NFKD", str(text).replace("'", ""))
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def spelled_alike(one: str, other: str) -> bool:
    """v1.0.158 (the owner, K.6: "evenin'" on the screen, "harbor" and
    "harbour"): one word written two ways - an apostrophe, "-in'" for
    "-ing", British or American - not a misreading."""
    one, other = plain(one), plain(other)
    if not one or not other:
        return False
    if same_spelling(one, other):
        return True
    bare = one.replace("'", "")
    return any(re.search(a, bare) and re.sub(a, b, bare) ==
               other.replace("'", "") for a, b in _SPELLINGS)


#: v1.0.158: a word of the screen that the lyrics write a little otherwise
#: (a typing error of the video) takes the lyrics' word from this likeness.
CLOSE_LEAST = 0.8
CLOSE_LENGTH = 4


def close_word(read: str, lyric: str) -> bool:
    """v1.0.158 (the owner: "In de meeste gevallen is de internet tekst
    beter. Die aanhouden als het verschil in woord niet al te groot is"):
    the screen's word and the lyrics' word differ only a little."""
    from difflib import SequenceMatcher

    read, lyric = plain(read).replace("'", ""), plain(lyric).replace("'", "")
    if read == lyric or min(len(read), len(lyric)) < CLOSE_LENGTH:
        return False
    return SequenceMatcher(None, read, lyric).ratio() >= CLOSE_LEAST


def differing(read: Sequence[str], lyric: Sequence[str]
              ) -> list[tuple[int, str]]:
    """v1.0.125 (the owner: "100% moet betrouwbaar zijn"): the words read
    that stand where the lyrics have another word, one for one - ``(index
    in read, the lyrics' word)``; both lists of :func:`plain` words."""
    from difflib import SequenceMatcher

    keep = [(index, word.replace("'", "")) for index, word in
            enumerate(read) if word.replace("'", "")]
    other = [word.replace("'", "") for word in lyric if word.replace("'", "")]
    out = []
    matcher = SequenceMatcher(None, [w for _i, w in keep], other,
                              autojunk=False)
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op != "replace" or a1 - a0 != b1 - b0:
            continue
        for k in range(a1 - a0):
            index, word = keep[a0 + k]
            if not same_spelling(word, other[b0 + k]):
                out.append((index, other[b0 + k]))
    return out


def alike(read: Sequence[str], lyric: Sequence[str]) -> set[int]:
    """v1.0.347: the indexes in ``read`` of the words the lyrics have in
    that very place. (What :func:`differing` leaves out is not alike yet:
    "whllte" stood proven on one in twenty discs, because another site had
    nothing there.)"""
    from difflib import SequenceMatcher

    keep = [(index, word.replace("'", "")) for index, word in
            enumerate(read) if word.replace("'", "")]
    other = [word.replace("'", "") for word in lyric if word.replace("'", "")]
    out = set()
    for op, a0, a1, b0, b1 in SequenceMatcher(
            None, [w for _i, w in keep], other,
            autojunk=False).get_opcodes():
        if op == "equal" or op == "replace" and a1 - a0 == b1 - b0:
            out |= {keep[a0 + k][0] for k in range(a1 - a0)
                    if op == "equal" or
                    same_spelling(keep[a0 + k][1], other[b0 + k])}
    return out


def short_of(read: str, lyric: str) -> bool:
    """Is ``read`` the lyrics' word ``lyric`` with a letter or two lost?
    Both plain (:func:`plain`)."""
    read, lyric = read.replace("'", ""), lyric.replace("'", "")
    if not read or len(read) >= len(lyric) or \
            len(lyric) - len(read) > SHORT_MOST or {read, lyric} in SPELLINGS:
        return False
    if read.endswith("in") and lyric == read + "g":
        return False
    rest = iter(lyric)
    return all(char in rest for char in read)


def correct_words(words: Sequence[str], lyric_lines: Sequence[str],
                  lexicon: Iterable[str] = (), memory: dict | None = None,
                  counts=None, off: Iterable[str] = ()
                  ) -> list[tuple[int, int, list[str], str]]:
    """I3 (the owner, 3 November, after python-lyrics-transcriber): the
    words of a line read off a picture put right by the lyrics, in steps,
    each only for words the lyrics and the word list do not confirm:

    * ``repeat`` - a word put right before in the same song gets the same
      right word again (a chorus is misread the same way);
    * ``split`` - a word read without its spaces (I2): into the lyrics'
      words, else into the most likely words (:func:`split_by_counts`);
    * ``letter`` - one letter from exactly one word of the lyrics;
    * ``sound`` - it sounds like exactly one word of the lyrics;
    * then the line is held against the lyrics' line that fits it best:
      a gap of unconfirmed words between words that agree becomes the
      lyrics' words when it has as many words (``count``), the same
      letters without spaces (``joined``) or as many syllables
      (``syllables``).

    Returns groups ``(first, last, new words, how)``: the words
    ``first..last`` (inclusive) of ``words`` become ``new words``; ``how``
    is "" for a word left as it was. ``memory`` (wrong -> right) is the
    song's, and grows. ``off``: steps of :data:`STEPS` left out."""
    from collections import Counter
    from difflib import SequenceMatcher

    memory = memory if memory is not None else {}
    off = set(off)
    lines = [str(line).split() for line in lyric_lines]
    lyric_words = [w for line in lines for w in line]
    lyrics = {plain(w) for w in lyric_words}
    lexicon = lexicon if isinstance(lexicon, (set, frozenset)) else \
        set(lexicon)
    counts = counts if counts is not None else Counter(
        plain(w) for w in lyric_words if plain(w))
    sounds: dict[str, set[str]] = {}
    for word in lyric_words:
        key = plain(word)
        if len(key) >= 3:
            sounds.setdefault(_key(key), set()).add(
                re.sub(r"^\W+|\W+$", "", word))

    def ok(word: str) -> bool:
        return _confirmed_by(word, lyrics, lexicon)

    def keep_case(was: str, right: str) -> str:
        lead = re.match(r"^\W*", was).group(0)
        tail = re.search(r"\W*$", was).group(0)
        core = was[len(lead):len(was) - len(tail)] if tail else \
            was[len(lead):]
        if core.isupper() and len(core) > 1:
            right = right.upper()
        return lead + right + tail

    # tokens: [text, first, last, how]
    tokens: list[list] = []
    for index, word in enumerate(words):
        text, how = str(word), ""
        key = plain(text)
        if key and not ok(text):
            if key in memory and "repeat" not in off:
                text, how = keep_case(text, memory[key]), "repeat"
            else:
                parts = None if "split" in off else (
                    split_in_words(text, lyrics) or
                    split_by_counts(text, counts, lexicon))
                if parts:
                    for part in parts:
                        tokens.append([part, index, index, "split"])
                    continue
                fixed = text if "letter" in off else \
                    fix_words([text], lyric_words, lexicon)[0]
                if plain(fixed) != key:
                    text, how = fixed, "letter"
                elif len(key) >= 3 and "sound" not in off:
                    alike = sounds.get(_key(key), set())
                    if len(alike) == 1:
                        text, how = keep_case(text, next(iter(alike))), \
                            "sound"
        tokens.append([text, index, index, how])
    line = _best_line([t[0] for t in tokens], lines) \
        if lines and "line" not in off else None
    if line:
        plains = [plain(t[0]) for t in tokens]
        other = [plain(w) for w in line]
        matcher = SequenceMatcher(None, plains, other, autojunk=False)
        for tag, i1, i2, j1, j2 in reversed(matcher.get_opcodes()):
            if tag != "replace" or i2 - i1 > GAP_MOST or j2 - j1 > GAP_MOST:
                continue
            gap = tokens[i1:i2]
            right = [re.sub(r"^\W+|\W+$", "", w) or w for w in line[j1:j2]]
            how = ""
            if i2 - i1 == j2 - j1 and all(
                    spelled_alike(t[0], w) or close_word(t[0], w)
                    for t, w in zip(gap, right)):
                # v1.0.158: the lyrics' word where the screen writes it a
                # little otherwise (British or American too); only the
                # screen's apostrophe ("evenin'") stays
                tokens[i1:i2] = [
                    [t[0] if same_spelling(plain(t[0]), plain(w))
                     else keep_case(t[0], w), t[1], t[2],
                     "" if same_spelling(plain(t[0]), plain(w))
                     else "close"]
                    for t, w in zip(gap, right)]
                continue
            if any(ok(t[0]) for t in gap):
                # v1.0.125 (the check of 9 November: "nee", "com", "now"
                # for "need", "come", "know" in 554 of the KaraFun videos
                # at 100 %): a word only a word list knows, a letter or two
                # short of the lyrics' word at its place, is that word
                if i2 - i1 != j2 - j1 or not all(
                        plain(t[0]) not in lyrics and short_of(
                            plain(t[0]), plain(w))
                        for t, w in zip(gap, right)):
                    continue
                how = "short"
            if how:
                pass
            elif i2 - i1 == j2 - j1:
                how = "count"
            elif _bare("".join(plains[i1:i2])) == \
                    _bare("".join(other[j1:j2])):
                how = "joined"
            elif sum(syllables(t[0]) for t in gap) == \
                    sum(syllables(w) for w in right):
                how = "syllables"
            if not how:
                continue
            first, last = min(t[1] for t in gap), max(t[2] for t in gap)
            if how in ("count", "short"):
                new = [[keep_case(t[0], w), t[1], t[2], how]
                       for t, w in zip(gap, right)]
            else:
                new = [[w, first, last, how] for w in right]
            tokens[i1:i2] = new
    # one group per stretch of words that changed together
    groups: list[tuple[int, int, list[str], str]] = []
    for text, first, last, how in tokens:
        if groups and first <= groups[-1][1]:
            g_first, g_last, g_words, g_how = groups[-1]
            hows = [h for h in (g_how, how) if h]
            groups[-1] = (g_first, max(g_last, last), g_words + [text],
                          "+".join(dict.fromkeys(
                              "+".join(hows).split("+"))) if hows else "")
        else:
            groups.append((first, last, [text], how))
    for first, last, new, how in groups:
        if how and first == last and len(new) == 1:
            was = plain(words[first])
            if was and was != plain(new[0]):
                memory[was] = re.sub(r"^\W+|\W+$", "", new[0]) or new[0]
    return groups
