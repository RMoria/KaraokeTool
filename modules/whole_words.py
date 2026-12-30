"""v1.0.347: words in pieces, and the letters the discs' reading takes for
others.

The owner, 28 December, on what the reviewers left open: "ik heb gezien
dat er dingen zoals 'daylig th' niet werden samengevoegd". Of the 9,346
words they could not choose, 2,099 were a word as soon as the second
reader's pieces were joined ("lig ht"), and 1,020 more had an ``i`` read
as ``lsl``, ``lll``, ``ltl``, ``lyyy``, ``lt`` or ``ia`` ("nlslght").

Two readings of the disc made apart from each other, the letters mended
and the pieces joined, that give the same real word are proof
(:func:`sure`): on 10,406 discs none of the words confirmed otherwise
was really another word, apart from the lyrics saying another form
("need", "needed") - which is why the lyrics have to agree.
"""
from __future__ import annotations

import difflib
import itertools
import re

#: What stands for an ``i``.
_FOR_I = re.compile(r"l?lsl|lll|ltl|l?lyo|l?yyy|[il]a|yl|lt|lyl|^l(?='|[mnfds])",
                    re.I)
#: ... and what else it can stand for.
_ELSE = {"lt": ["l", "it"], "lll": ["li"], "llsl": ["li"], "llyo": ["li"]}
#: Places mended in one word at most.
_PLACES = 4
#: Without their apostrophe no words of the lists.
_SHORT = {"ill": "I'll", "ive": "I've", "im": "I'm", "id": "I'd"}
#: Short words that are no pieces.
_SMALL = frozenset("a i o am an as at be by do go he if in is it me my no "
                   "of on or so to up us we".split())


def _plain(text) -> str:
    from .open_words import _plain as plain

    return plain(str(text)).replace(" ", "")


def known(word: str) -> bool:
    """A real word (also "goin'")."""
    from .open_words import known_words

    text = _plain(word)
    words = known_words()
    return len(text) > 1 and (
        text in words or text in _SHORT or
        text.endswith("in") and text + "g" in words)


def joined(text: str) -> str:
    """``text`` without its spaces; a capital I inside a word small."""
    out = re.sub(r"\s+", "", str(text))
    if re.search("[a-z]", out):
        out = out[:1] + re.sub(r"I(?=[a-z']|$)", "i", out[1:])
    return out


def whole(text: str) -> str:
    """A word in pieces ("I n", "g i rl") as one; anything else, two words
    as well, as it is."""
    parts = str(text).split()
    if len(parts) < 2 or not all(map(_plain, parts)) or \
            all(_plain(part) in _SMALL or
                len(_plain(part)) > 2 and known(part) for part in parts):
        return text
    word = joined(text)
    if parts[0] in ("I", "i") and _plain(word) in _SHORT:
        return _SHORT[_plain(word)]
    return word if known(word) else text


def marked(word: str, read: str) -> str:
    """``word`` with the apostrophe ``read`` has, or a space for it ("Im"
    for "Ll'm", "I m")."""
    if re.search(r"\w[' ]+\w", read) and "'" not in word:
        return _SHORT.get(_plain(word), word)
    return word


#: v1.0.352: a "?" inside a word stands for a letter nobody knew.
_MARK = re.compile(r"(?<=[^\W\d_])\?+(?=[^\W\d_])")
_AFTER = re.compile(r"\?+(?=(?:s|t|m|d|ll|re|ve)$)", re.I)


def marked_inside(text) -> bool:
    return bool(_MARK.search(str(text)))


def unmarked(text: str, others=()) -> str:
    """``text`` without the "?" inside it: the one of ``others`` it is, an
    apostrophe, or nothing there when a real word is left; ``""`` when
    nobody can tell."""
    text = str(text)
    if not marked_inside(text):
        return text
    fits = re.compile("".join(
        r"\w?'?" if part == "?" else re.escape(part)
        for part in re.split(r"(\?)", text) if part), re.I)
    for other in others:
        other = str(other or "").strip()
        if other and not marked_inside(other) and known(other) and \
                fits.fullmatch(other):
            return other
    for new in (_AFTER.sub("'", text), _MARK.sub("", text)):
        if not marked_inside(new) and known(new):
            return new
    return ""


def cased(word: str, read: str) -> str:
    """``word`` in the capitals of ``read``."""
    letters = [ch for ch in read if ch.isalpha() and ch not in "iIl"]
    if len(letters) > 1 and \
            sum(ch.isupper() for ch in letters) * 2 > len(letters):
        return word.upper()
    low = word.lower()
    if low == "i" or low.startswith("i'") or read[:1].isupper():
        return low[:1].upper() + low[1:]
    return low


def repaired(read: str, others=()) -> list[str]:
    """The real words ``read`` can be with its letters mended, at most
    two, the nearest to ``others`` first."""
    read = str(read)
    places = list(_FOR_I.finditer(read))[:_PLACES]
    found: dict[str, str] = {}
    for picks in itertools.product(*(
            [place.group(), "i"] + _ELSE.get(place.group().lower(), [])
            for place in places)):
        out, at = "", 0
        for place, pick in zip(places, picks):
            out += read[at:place.start()] + pick
            at = place.end()
        out += read[at:]
        if out != read and out.lower() not in found and known(out):
            found[out.lower()] = out
    near = [joined(other).lower() for other in others]

    def far(word: str):
        return -max([difflib.SequenceMatcher(None, word, other).ratio()
                     for other in near] or [0.0]), len(word)
    return [found[word] for word in sorted(found, key=far)[:2]]


def sure(read: str, reader: str, lyric: str = "") -> str:
    """The word the letters (``read``) and the second reader have alike
    once the letters are mended and the pieces joined, ``""`` when they
    have not, when ``read`` is a word as it stands, or when the lyrics say
    another one."""
    read = str(read).strip()
    whole = joined(reader)
    if not whole or " " in read or known(read) or not known(whole):
        return ""
    if lyric and _plain(lyric) != _plain(whole):
        return ""
    word = next((one for one in repaired(read, [reader])
                 if _plain(one) == _plain(whole)), "")
    # ("Ias" may be "las" as well as "is": an I for an l is as common)
    if not word or any(known(other) and _plain(other) != _plain(word)
                       for other in (read.replace("I", "l"),
                                     read.replace("l", "I"))):
        return ""
    return cased(word, read)
