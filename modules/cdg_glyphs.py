"""The letters of a karaoke CD read by their exact shape (v1.0.73,
v1.0.75).

A CD+G draws its text with a bitmap font: every "e" of a font is the
same pixels, on every line and every disc that uses the font. So a
letter does not have to be guessed by a text reader each time - once it
is known which character a shape is, every later copy of that shape is
read exactly. That is how a reading can reach 100 %:

* the round (:func:`modules.cdg.read_song`) cuts every sung line into
  its glyphs: the pieces of the letters (without their outline) that
  hang together, a dot or accent joined to the piece under it. A glyph
  is kept as its pixels and its height above the line's baseline - a
  comma and an apostrophe are the same shape at another height. The
  text reader still reads the line, as before;
* the program keeps one table of glyphs for all discs
  (``cdg_text/glyphs.json``, :class:`Table`) and lets every reading vote:
  a word the text reader read with as many characters as the word has
  glyphs gives each glyph its character; a word the lyrics corrected
  votes twice. A glyph's character is certain when enough votes agree;
* two letters that touch (an "r" whose arm meets the "y") are one piece;
  such a piece is read when it is exactly the pixels of known glyphs
  side by side (:meth:`Table.explain`);
* shapes that are two characters in the font (a capital "I" and a small
  "l" can be one bar) are decided by the word they make: the one found
  in the lyrics or among the words read before;
* a word is "exact" when every glyph of it is certain. Its text then
  comes from the glyphs, not from the reader and not from the lyrics;
  a word that is not exact keeps what the reader made of it.

Nothing of the text goes into logs; the table holds shapes and votes.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

logger = logging.getLogger(__name__)

TABLE = "glyphs.json"
#: A glyph's character is certain from this many votes (weights) ...
SURE_VOTES = 3
#: ... when this share of them agrees.
SURE_SHARE = 0.75
#: Characters a font may draw as one shape (a capital I and a small l
#: are often one bar). Two of one set share a shape when together they
#: have :data:`TWIN_SHARE` of the votes, each at least
#: :data:`TWIN_LEAST`; other characters that disagree are misreadings
#: and the majority decides.
TWINS = (frozenset("Il1|"), frozenset("O0"))
TWIN_SHARE = 0.9
TWIN_LEAST = 0.1
#: What a vote of the lyrics weighs against one of the text reader.
LYRICS_WEIGHT = 2
#: The reader votes only for words it read with this confidence (a word
#: misread with as many letters gives its letters to the wrong glyphs).
VOTE_CONF = 90.0
#: A piece is explained by at most this many known glyphs side by side.
MAX_PARTS = 4
#: v1.0.74: comparisons one piece may cost before it counts as unknown.
MAX_TRIES = 20000
#: A piece not explained is tried again when the known glyphs grew by
#: this factor.
RETRY_GROWTH = 1.1
_NOT_TRIED = object()
#: v1.0.75: many votes with a clear lead are certain too.
STRONG_VOTES = 20
STRONG_SHARE = 0.6
#: Two characters whose votes together have this share are the word's to
#: decide between (the lyrics or the words read before).
CONFLICT_SHARE = 0.8
#: A shape this many pixels from one known glyph, and no other within
#: :data:`NEAR_MARGIN` more, is that glyph.
NEAR_PIXELS = 2
NEAR_MARGIN = 2
#: Of several fitting words, one this many times as common is the word.
DOMINANT = 5
#: What a vote of the title screen weighs.
INTRO_WEIGHT = 1
#: A line whose letters are this much smaller than the disc's is backing.
SMALL_SHARE = 0.75
#: The gaps a font's word gap is learned from, at least, each side.
GAP_LEAST = 50
#: The word gap is chosen between these (empty pixel columns).
GAP_LOW, GAP_HIGH = 2, 16


# ---------------------------------------------------------------------------
# In the round: a line cut into glyphs
# ---------------------------------------------------------------------------

def _pieces(mask: np.ndarray) -> list[tuple[int, int, np.ndarray]]:
    """The pieces of a band: ``(x0, x1, piece mask)``, left to right.
    Pixels that touch (also on a corner) are one piece; a piece that
    stands over or under another (a dot, an accent, a colon) is joined
    to it."""
    from scipy import ndimage

    labels, count = ndimage.label(mask, structure=np.ones((3, 3), int))
    if not count:
        return []
    found = ndimage.find_objects(labels)
    items = sorted(([part[1].start, part[1].stop, [number + 1]]
                    for number, part in enumerate(found)),
                   key=lambda item: (item[0], item[1]))
    joined: list[list] = []
    for x0, x1, numbers in items:
        if joined:
            a, b, before = joined[-1]
            overlap = min(b, x1) - max(a, x0)
            if overlap > 0 and overlap >= 0.5 * min(b - a, x1 - x0):
                joined[-1] = [min(a, x0), max(b, x1), before + numbers]
                continue
        joined.append([x0, x1, numbers])
    out = []
    for x0, x1, numbers in joined:
        piece = np.isin(labels[:, x0:x1], numbers)
        out.append((int(x0), int(x1), piece))
    return out


def shape_text(piece: np.ndarray, offset: int) -> str:
    """A glyph as text: ``"height,width,offset,hex"`` (rows of bits)."""
    height, width = piece.shape
    bits = np.packbits(piece.astype(np.uint8), axis=1)
    return f"{height},{width},{offset},{bits.tobytes().hex()}"


def shape_of(text: str) -> tuple[np.ndarray, int]:
    """The pixels and the offset (rows above the baseline, negative)
    of :func:`shape_text`."""
    height, width, offset, data = text.split(",")
    height, width = int(height), int(width)
    row = (width + 7) // 8
    bits = np.frombuffer(bytes.fromhex(data), np.uint8).reshape(height, row)
    return np.unpackbits(bits, axis=1)[:, :width].astype(bool), int(offset)


def key_of(shape: str) -> str:
    return hashlib.md5(shape.encode("ascii")).hexdigest()[:12]


def _alt_shape(piece: np.ndarray, text: np.ndarray, x0: int, x1: int,
               baseline: int) -> str | None:
    """v1.0.75: the glyph with its outline - the pixels of the text that
    touch the piece. A second mark of the same letter: when the outline
    colour of a line is taken wrongly, the fill changes, the letter with
    its outline does not."""
    from scipy import ndimage

    height, width = text.shape
    left, right = max(0, x0 - 1), min(width, x1 + 1)
    whole = np.zeros((height, right - left), bool)
    whole[:, x0 - left:x0 - left + piece.shape[1]] = piece
    grown = ndimage.binary_dilation(whole, structure=np.ones((3, 3), bool))
    found = grown & text[:, left:right]
    rows = np.nonzero(found.any(axis=1))[0]
    columns = np.nonzero(found.any(axis=0))[0]
    if not len(rows) or not len(columns):
        return None
    found = found[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    return shape_text(found, int(rows[0]) - baseline)


def cut_line(mask: np.ndarray, columns: dict[int, float],
             text: np.ndarray | None = None
             ) -> tuple[list[list], dict[str, str]]:
    """The glyphs of one sung line: ``[[key, x0, x1, start, end, alt],
    ...]`` left to right, and their shapes (key -> :func:`shape_text`).
    The times are those at which the wipe passed the glyph's columns;
    ``alt`` (v1.0.75, with ``text``: the band with the outlines) is the
    key of the glyph with its outline, or ``None``."""
    pieces = _pieces(mask)
    if not pieces:
        return [], {}
    tight = []
    for x0, x1, piece in pieces:
        rows = np.nonzero(piece.any(axis=1))[0]
        tight.append((x0, x1, piece, int(rows[0]), int(rows[-1])))
    # the baseline: where most glyphs end
    baseline = Counter(bottom for *_rest, bottom in tight).most_common(1)[0][0]
    glyphs, shapes = [], {}
    for x0, x1, piece, top, bottom in tight:
        shape = shape_text(piece[top:bottom + 1], top - baseline)
        key = key_of(shape)
        shapes[key] = shape
        alt = None
        if text is not None:
            other = _alt_shape(piece, text, x0, x1, baseline)
            if other is not None:
                alt = key_of(other)
                shapes[alt] = other
        times = [moment for x, moment in columns.items() if x0 <= x < x1]
        glyphs.append([key, x0, x1,
                       round(min(times), 3) if times else None,
                       round(max(times), 3) if times else None, alt])
    return glyphs, shapes


# ---------------------------------------------------------------------------
# Words: glyphs with a word gap between them
# ---------------------------------------------------------------------------

def word_gap(lines: Iterable[list]) -> int:
    """The smallest gap (empty columns) between two words of a disc: the
    split of all gaps between glyphs that best parts the many small gaps
    within words from the larger ones between them (Otsu)."""
    gaps = []
    for glyphs in lines:
        gaps += [b[1] - a[2] for a, b in zip(glyphs, glyphs[1:])]
    # a far gap (two pieces of text on one band) says nothing of words
    gaps = [gap for gap in gaps if 0 <= gap <= GAP_HIGH]
    if not gaps:
        return 5
    values = np.array(gaps, float)
    best, chosen = -1.0, 5
    for split in range(GAP_LOW, GAP_HIGH + 1):
        low, high = values[values < split], values[values >= split]
        if not len(low) or not len(high):
            continue
        score = len(low) * len(high) * (low.mean() - high.mean()) ** 2
        if score > best:
            best, chosen = score, split
    return chosen


def gap_from(inside: Counter, between: Counter) -> int | None:
    """v1.0.75: the word gap of a font from the gaps the text reader put
    inside words and between them: the split with the fewest of either
    on the wrong side; ``None`` with too few of them."""
    if sum(inside.values()) < GAP_LEAST or sum(between.values()) < GAP_LEAST:
        return None
    best = None
    for split in range(GAP_LOW, GAP_HIGH + 1):
        wrong = sum(n for gap, n in inside.items() if int(gap) >= split) + \
            sum(n for gap, n in between.items() if int(gap) < split)
        if best is None or wrong < best[0]:
            best = (wrong, split)
    return best[1]


def words_of(glyphs: list, gap: int) -> list[list]:
    """The glyphs of a line in words."""
    out: list[list] = []
    for glyph in glyphs:
        if out and glyph[1] - out[-1][-1][2] < gap:
            out[-1].append(glyph)
        else:
            out.append([glyph])
    return out


def _letters(text: str) -> list[str]:
    return [char for char in str(text) if not char.isspace()]


def _plain(word: str) -> str:
    return re.sub(r"[^\w']", "", str(word).lower())


def _alt(glyph: list) -> str | None:
    return glyph[5] if len(glyph) > 5 else None


# ---------------------------------------------------------------------------
# What the text says beside the song (v1.0.75)
# ---------------------------------------------------------------------------

#: A line that is only a direction for the singer, not sung.
_INSTRUCTION = re.compile(
    r"(?i)^\W*(?:speak|spoken|talk|talking|instrumental|repeat|chorus|"
    r"solo|guitar solo|music|rap|x\s*\d+|\d+\s*x|\d+\s*times|"
    # v1.0.158 (the owner, the golden set: a count-down is no text)
    r"break|intro|outro|count\s*in|\d+\s*bars?|bar\s*\d+|[\d\s.,-]+)\W*$")
#: A word at the start of a line that says how the rest is done.
_INSTRUCTION_WORD = re.compile(r"(?i)^\W*(?:speak|spoken|talk|rap|whisper)"
                               r"\w*\W*:\W*$|^\((?:spoken|speak|talk)\)$")
#: Marks alone before a line: a count-in's arrows, a dash.
_LEAD_MARK = re.compile(r"^[-\u2013\u2014>\u00bb\u25ba\u25b6\u2192]+$")
#: Words that are no words of the song (sung, but ad-libs).
ADLIBS = frozenset("oh ooh oooh ohh ah aah ahh yeah yeh yea hey ho la na "
                   "da do doo ba woo whoa wo uh huh mm mmm hmm ay ayy "
                   "yo".split())


def is_adlib(text: str) -> bool:
    words = re.findall(r"[a-z]+", str(text).lower())
    return bool(words) and all(word in ADLIBS for word in words)


def _mark_line(line: dict, small: bool) -> None:
    """Instructions and backing vocals on one line."""
    words = line.get("words") or []
    text = " ".join(word["text"] for word in words)
    line.pop("kind", None)
    if words and (_INSTRUCTION.match(text) or not re.search(r"\w", text)):
        line["kind"] = "instruction"
        return
    if words and _INSTRUCTION_WORD.match(words[0]["text"]):
        words[0]["kind"] = "instruction"
    for word in words[:-1]:
        # v1.0.353 (the owner, of twenty discs: "> > >" and "-" before a
        # line are no use): the maker's marks that lead a line in
        if not _LEAD_MARK.match(str(word["text"])):
            break
        word["kind"] = "instruction"
    stripped = text.strip()
    if small or (stripped.startswith("(") and stripped.endswith(")")):
        line["kind"] = "backing"
    inside = False
    for word in words:
        if word["text"].startswith("("):
            inside = True
        if inside:
            word["backing"] = True
        if word["text"].endswith(")"):
            inside = False


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------

class Table:
    """Every glyph seen, with the votes for its character."""

    def __init__(self, data: dict | None = None,
                 fixed: dict | None = None) -> None:
        data = data or {}
        self.shapes: dict[str, str] = dict(data.get("shapes") or {})
        self.votes: dict[str, Counter] = {
            key: Counter(value) for key, value in
            (data.get("votes") or {}).items()}
        self.learned: dict[str, str] = dict(data.get("learned") or {})
        #: v1.0.152: per disc the words the reviewers' answers voted for
        self.answered: dict[str, list] = {
            name: list(ids) for name, ids in
            (data.get("answered") or {}).items()}
        self.words: Counter = Counter(data.get("words") or {})
        #: v1.0.75: the exact words per language (langdetect's code)
        self.lang_words: dict[str, Counter] = {
            lang: Counter(counts)
            for lang, counts in (data.get("lang_words") or {}).items()}
        #: v1.0.75: per font the gaps the reader put inside / between words
        self.gaps: dict[str, dict[str, Counter]] = {
            font: {side: Counter({int(k): v for k, v in counts.items()})
                   for side, counts in sides.items()}
            for font, sides in (data.get("gaps") or {}).items()}
        #: v1.0.75: characters checked by hand (``glyph_labels.json``):
        #: key -> character, or "I|l" for a shape two characters share.
        self.fixed: dict[str, str] = dict(fixed or {})
        #: key -> (characters or None, known glyphs at the time)
        self._explained: dict[str, tuple] = {}
        self._near: dict[str, tuple] = {}
        self._by_offset: dict | None = None
        self._known_count = 0
        self._tallest = self._widest = 0
        self._tries = MAX_TRIES

    # -- keeping -----------------------------------------------------------

    @classmethod
    def load(cls, path: Path) -> "Table":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        return cls(data, load_labels(path.parent))

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + ".tmp")
        spare.write_text(json.dumps(
            {"version": 2, "shapes": self.shapes,
             "votes": {key: dict(value) for key, value in self.votes.items()},
             "learned": self.learned, "answered": self.answered,
             "words": dict(self.words),
             "lang_words": {lang: dict(counts) for lang, counts in
                            self.lang_words.items()},
             "gaps": {font: {side: {str(k): v for k, v in counts.items()}
                             for side, counts in sides.items()}
                      for font, sides in self.gaps.items()}},
            ensure_ascii=False), encoding="utf-8")
        spare.replace(path)

    # -- learning ----------------------------------------------------------

    def _vote(self, glyph: list, letter: str, weight: int) -> None:
        for key in (glyph[0], _alt(glyph)):
            if key:
                self.votes.setdefault(key, Counter())[letter] += weight

    def learn_answers(self, name: str, song: dict) -> int:
        """v1.0.152 (E.15 of 17 November, 23,108 words: right 8,226 ->
        8,957, wrong 12,396 -> 11,044): the words the reviewers' answers
        settled (``confirmed`` "task...") vote for their glyphs as the
        lyrics do, each word once."""
        from . import glyph_answers, open_words

        done = set(self.answered.get(name) or ())
        new = []
        voted = 0
        for line, word, group in glyph_answers.groups(song):
            if not str(word.get("confirmed") or "").startswith("task"):
                continue
            key = open_words.cd_word_id(line, word)
            letters = _letters(word.get("text", ""))
            if key in done or len(letters) != len(group):
                continue
            for glyph, letter in zip(group, letters):
                self._vote(glyph, letter, LYRICS_WEIGHT)
                voted += 1
            new.append(key)
        if new:
            self.shapes.update(song.get("shapes") or {})
            self.answered[name] = sorted(done | set(new))
            self._by_offset = None
            self._explained, self._near = {}, {}
        return voted

    def fully_learned(self, name: str, stamp: str, lyrics: bool,
                      intro: bool) -> bool:
        """v1.0.99 (C.3 learned for 14 hours, every disc every run): has
        this disc taught all it can - its reading, its lyrics (and the
        near words of them) and its title screen - for this ``stamp``?"""
        done = self.learned.get(name, "")
        before, _sep, parts = done.partition("|")
        if before != stamp:
            return False
        wanted = {"ocr"} | ({"intro"} if intro else set())
        if not wanted <= set(parts.split(",")):
            return False
        # the lyrics taught their part when the near words were learned
        return not lyrics or self.learned.get(name + "|near") == stamp

    def learn(self, name: str, song: dict, stamp: str = "",
              names: tuple[str, str] | None = None) -> int:
        """The votes of one disc; returns how many glyphs got a vote.

        Every part is learned once per disc and ``stamp`` (v1.0.75): the
        reader's words, the lyrics (a word the lyrics corrected votes for
        the lyrics' spelling too - so a disc read before its lyrics were
        fetched still learns from them later) and the title screen
        (``names``: the artist and title of the file name)."""
        if not song.get("shapes"):
            return 0
        done = self.learned.get(name, "")
        before_stamp, _sep, parts = done.partition("|")
        parts_done = set(parts.split(",")) if before_stamp == stamp and \
            parts else set()
        if done == stamp:                       # learned before 1.0.75
            parts_done = {"ocr"}
        lyrics = any("read" in word for line in song["lines"]
                     for word in line.get("words") or [])
        wanted = {"ocr"} | ({"lyrics"} if lyrics else set()) | \
            ({"intro"} if names and song.get("intro") else set())
        todo = wanted - parts_done
        if not todo:
            return 0
        self.learned[name] = stamp + "|" + ",".join(sorted(parts_done | todo))
        self.shapes.update(song["shapes"])
        self._by_offset = None
        gap = word_gap(line.get("glyphs") or [] for line in song["lines"])
        font = self.font_of(song)
        voted = 0
        for line in song["lines"]:
            glyphs = line.get("glyphs") or []
            if not glyphs:
                continue
            ours = words_of(glyphs, gap)
            spans = []
            for word in line.get("words") or []:
                if "x0" not in word:
                    continue
                theirs = [group for group in ours
                          if min(group[-1][2], word["x1"])
                          - max(group[0][1], word["x0"]) > 0]
                if len(theirs) != 1:
                    continue
                group = theirs[0]
                # the reader's word must cover just this word
                if sum(1 for other in line["words"] if "x0" in other
                       and min(group[-1][2], other["x1"])
                       - max(group[0][1], other["x0"]) > 0) != 1:
                    continue
                spans.append(group)
                sure = float(word.get("conf", 0)) >= VOTE_CONF
                read = word.get("read", word["text"])
                for text, weight, part, always in (
                        (read, 1, "ocr", sure),
                        (word["text"] if "read" in word else None,
                         LYRICS_WEIGHT, "lyrics", True)):
                    if not text or part not in todo:
                        continue
                    letters = _letters(text)
                    if len(letters) != len(group):
                        continue
                    if always:
                        for glyph, letter in zip(group, letters):
                            self._vote(glyph, letter, weight)
                            voted += 1
                    else:
                        voted += self._one_unknown(group, letters, weight)
            if font and "ocr" in todo:
                self._learn_gaps(font, glyphs, spans)
        if "intro" in todo:
            voted += self._learn_intro(song, names)
        self._by_offset = None                  # the votes changed
        return voted

    def learn_near(self, name: str, song: dict, vocabulary: Iterable[str],
                   lexicon: frozenset | set = frozenset(),
                   stamp: str = "") -> int:
        """v1.0.95 (the owner: solve the small remains and let the program
        do so from then on): a word read from certain glyphs that is not in
        the lyrics, but becomes a word of the lyrics when exactly one of
        its glyphs stands for other letters, votes for those letters for
        that glyph. On 27 October a joined "th" stood as "tbh" in
        "everytbhing" and an "i" as "ll" in "drllft" on many discs; the
        votes of disc after disc put the glyph right, also where the
        lyrics are not there. Once per disc."""
        from . import text_check

        marker = name + "|near"
        if self.learned.get(marker) == stamp:
            return 0
        lyric = {text_check.plain(w) for w in vocabulary
                 if len(text_check.plain(w)) >= 3}
        if not lyric:
            return 0
        self.learned[marker] = stamp
        font = self.font_of(song)
        gap = self.gap_for(font) or word_gap(
            line.get("glyphs") or [] for line in song.get("lines") or [])
        voted = 0
        for line in song.get("lines") or []:
            for group in words_of(line.get("glyphs") or [], gap):
                labels = [self.glyph_choice(g)[0] for g in group]
                if not group or any(label is None for label in labels):
                    continue
                word = "".join(labels)
                key = text_check.plain(word)
                if len(key) < 4 or text_check.confirmed(key, lyric,
                                                        lexicon):
                    continue
                fixes = set()
                for other in lyric:
                    if abs(len(other) - len(key)) > 2:
                        continue
                    for i, label in enumerate(labels):
                        head = "".join(labels[:i]).lower()
                        tail = "".join(labels[i + 1:]).lower()
                        if len(head) + len(tail) > len(other) or \
                                not other.startswith(head) or \
                                not other.endswith(tail):
                            continue
                        new = other[len(head):len(other) - len(tail)]
                        if 1 <= len(new) <= 2 and new != label.lower() \
                                and new.isalpha():
                            fixes.add((i, new))
                if len(fixes) != 1:
                    continue
                i, new = fixes.pop()
                if group[i][0] in self.fixed:
                    continue
                if labels[i].isupper():
                    new = new.upper()
                self._vote(group[i], new, LYRICS_WEIGHT)
                voted += 1
        self._by_offset = None
        return voted

    def _one_unknown(self, group: list, letters: list[str],
                     weight: int) -> int:
        """v1.0.75: a word the reader was not sure of still teaches one
        glyph - when every other glyph of it is certain and is what the
        reader read. Letters seen too seldom to be voted for by sure words
        are learned so."""
        if len(group) < 2:                  # nothing to confirm it by
            return 0
        unknown = []
        for glyph, letter in zip(group, letters):
            sure, _twins = self.choice(glyph[0])
            if sure is None:
                unknown.append((glyph, letter))
            elif sure != letter:
                return 0
        if len(unknown) != 1:
            return 0
        self._vote(unknown[0][0], unknown[0][1], weight)
        return 1

    def _learn_gaps(self, font: str, glyphs: list, spans: list) -> None:
        sides = self.gaps.setdefault(font, {"in": Counter(),
                                            "out": Counter()})
        inside_pairs = set()
        for group in spans:
            for a, b in zip(group, group[1:]):
                inside_pairs.add((a[1], b[1]))
        start_of = {group[0][1] for group in spans}
        for a, b in zip(glyphs, glyphs[1:]):
            gap = b[1] - a[2]
            if not 0 <= gap <= GAP_HIGH:
                continue
            if (a[1], b[1]) in inside_pairs:
                sides["in"][gap] += 1
            elif b[1] in start_of:
                sides["out"][gap] += 1

    def _learn_intro(self, song: dict, names) -> int:
        """v1.0.75: the title screen shows the artist and the title in the
        font of the disc, and the file name says what they are. A band of
        the screen whose words have the lengths of the artist's or the
        title's words votes for their letters - in the case the glyph's
        height allows (a screen in capitals votes capitals)."""
        voted = 0
        wanted = [[word for word in str(text).split() if word]
                  for text in names if text]
        for glyphs in song.get("intro") or []:
            if not glyphs:
                continue
            groups = words_of(glyphs, word_gap([glyphs]))
            lengths = [len(group) for group in groups]
            for words in wanted:
                if lengths != [len(_letters(word)) for word in words]:
                    continue
                tall = max(_height(self.shapes.get(g[0])) for g in glyphs)
                for group, word in zip(groups, words):
                    letters = _letters(word)
                    capitals = all(_height(self.shapes.get(g[0])) >= 0.8 * tall
                                   for g in group)
                    for glyph, letter in zip(group, letters):
                        if capitals and letter.isalpha():
                            letter = letter.upper()
                        high = _height(self.shapes.get(glyph[0])) >= 0.8 * tall
                        if letter.isalpha() and letter.isupper() != high and \
                                letter.lower() not in "bdfhklt":
                            continue
                        self._vote(glyph, letter, INTRO_WEIGHT)
                        voted += 1
                break
        return voted

    # -- reading -----------------------------------------------------------

    def choice(self, key: str) -> tuple[str | None, list[str]]:
        """``(character, [])`` when the glyph is certain, ``(None,
        [two characters])`` when it is a shape two characters share (or,
        v1.0.75, two characters the votes keep apart - the word decides),
        ``(None, [])`` when it is not known (yet)."""
        fixed = self.fixed.get(key)
        if fixed:
            parts = fixed.split("|")
            return (fixed, []) if len(parts) == 1 else (None, parts)
        votes = self.votes.get(key)
        if votes:
            total = sum(votes.values())
            ranked = votes.most_common(2)
            top, weight = ranked[0]
            if len(ranked) == 2 and total >= SURE_VOTES:
                second, other = ranked[1]
                if any({top, second} <= twins for twins in TWINS) and \
                        (weight + other) >= TWIN_SHARE * total and \
                        other >= TWIN_LEAST * total:
                    return None, [top, second]
            if weight >= SURE_VOTES and weight >= SURE_SHARE * total:
                return top, []
            # v1.0.75: many votes with a clear lead are certain too
            if weight >= STRONG_VOTES and weight >= STRONG_SHARE * total:
                return top, []
        found = self.explain(key)
        if found:
            return found, []
        near = self.nearest(key)
        if near:
            return near, []
        if votes and len(votes) >= 2 and sum(votes.values()) >= SURE_VOTES:
            ranked = votes.most_common(2)
            total = sum(votes.values())
            if ranked[0][1] + ranked[1][1] >= CONFLICT_SHARE * total:
                return None, [ranked[0][0], ranked[1][0]]
        return None, []

    def glyph_choice(self, glyph: list) -> tuple[str | None, list[str]]:
        """:meth:`choice` of a glyph, by its outline mark when its own
        shape is not known. v1.0.125: a glyph far wider than its letter on
        this disc is two letters that touch - not known."""
        # v1.0.130: split into the letters it is made of, when that can be
        # done in one way only (a wide glyph, or one not known at all)
        text = getattr(self, "_split_text", {}).get(glyph[0])
        if text:
            return text, []
        if glyph[0] in getattr(self, "_wide", ()):
            return None, []
        found = self.choice(glyph[0])
        if found == (None, []) and _alt(glyph):
            alt = self.choice(_alt(glyph))
            if alt[0] is not None:
                return alt
        return found

    def _known(self) -> dict:
        """The certain glyphs by offset: ``offset -> [(pixels, char)]``."""
        if self._by_offset is None:
            self._by_offset = {}
            self._known_count = 0
            self._tallest = self._widest = 0
            sure = {}
            for key, votes in self.votes.items():
                total = sum(votes.values())
                top, weight = votes.most_common(1)[0]
                if weight >= SURE_VOTES and weight >= SURE_SHARE * total:
                    sure[key] = top
            for key, char in self.fixed.items():
                if "|" not in char:
                    sure[key] = char
            for key, char in sure.items():
                if key not in self.shapes:
                    continue
                pixels, offset = shape_of(self.shapes[key])
                self._by_offset.setdefault(offset, []).append((pixels, char))
                self._known_count += 1
                self._tallest = max(self._tallest, pixels.shape[0])
                self._widest = max(self._widest, pixels.shape[1])
        return self._by_offset

    def nearest(self, key: str) -> str | None:
        """v1.0.75: a shape one or two pixels from exactly one known glyph
        (of the same size and height) is that glyph - a remnant of the
        outline or of the wipe changes a pixel, not the letter. Two
        known glyphs about as near: no answer."""
        known = self._known()
        count = self._known_count
        kept = self._near.get(key)
        if kept is not None and (kept[0] is not None or
                                 count < kept[1] * RETRY_GROWTH):
            return kept[0]
        shape = self.shapes.get(key)
        found = None
        if shape is not None:
            pixels, offset = shape_of(shape)
            distances = []
            for glyph_offset in (offset - 1, offset, offset + 1):
                for glyph, char in known.get(glyph_offset, ()):
                    if abs(glyph.shape[0] - pixels.shape[0]) > 1 or \
                            abs(glyph.shape[1] - pixels.shape[1]) > 1:
                        continue
                    distances.append((_distance(pixels, glyph), char))
            distances.sort(key=lambda item: item[0])
            if distances and distances[0][0] <= NEAR_PIXELS:
                best, char = distances[0]
                rivals = [c for d, c in distances[1:]
                          if d < best + NEAR_MARGIN and c != char]
                if not rivals:
                    found = char
        self._near[key] = (found, count)
        return found

    def explain(self, key: str) -> str | None:
        """A piece that is known glyphs touching each other: their
        characters, when the piece is exactly their pixels side by
        side; else ``None``.

        v1.0.74: a piece larger than :data:`MAX_PARTS` letters (a logo,
        a big title) is not tried, a try stops after :data:`MAX_TRIES`
        comparisons, and what was found is kept: a piece that could not
        be explained is tried again only when the known glyphs grew by
        :data:`RETRY_GROWTH` - on 20 October a logo of 192x288 pixels
        took 43 s, and was tried again for every disc."""
        known = self._known()
        count = self._known_count
        kept = self._explained.get(key, _NOT_TRIED)
        if kept is not _NOT_TRIED:
            found, at = kept
            if found is not None or count < at * RETRY_GROWTH or count == at:
                return found
        shape = self.shapes.get(key)
        if shape is None or not known:
            return None
        pixels, offset = shape_of(shape)
        found = None
        if pixels.shape[0] <= self._tallest and \
                pixels.shape[1] <= MAX_PARTS * self._widest:
            self._tries = MAX_TRIES
            found = self._split(pixels, offset, MAX_PARTS)
        self._explained[key] = (found, count)
        return found

    def _split(self, pixels: np.ndarray, offset: int, parts: int
               ) -> str | None:
        """``pixels`` (top row at ``offset``) as known glyphs from its
        left edge on. A glyph must fill the piece's first column exactly
        (v1.0.74: a dot or a comma no longer fits the start of anything,
        which made the search explode)."""
        height, width = pixels.shape
        if not pixels.any():
            return ""
        if parts <= 0:
            return None
        columns = np.nonzero(pixels.any(axis=0))[0]
        left = int(columns[0])
        column = pixels[:, left]
        rows = np.nonzero(column)[0]
        for glyph_offset, known in self._known().items():
            row = glyph_offset - offset
            if row < 0 or row > rows[0]:
                continue
            for glyph, char in known:
                gh, gw = glyph.shape
                if row + gh > height or left + gw > width or \
                        row + gh <= rows[-1]:
                    continue
                self._tries -= 1
                if self._tries < 0:
                    return None
                placed = np.zeros(height, bool)
                placed[row:row + gh] = glyph[:, 0]
                if not np.array_equal(placed, column):
                    continue
                window = pixels[row:row + gh, left:left + gw]
                if not np.array_equal(window & glyph, glyph):
                    continue
                rest = pixels.copy()
                rest[row:row + gh, left:left + gw] &= ~glyph
                if not rest.any():
                    return char
                used = np.nonzero(rest.any(axis=1))[0]
                tail = rest[used[0]:used[-1] + 1]
                found = self._split(tail, offset + int(used[0]), parts - 1)
                if found is not None:
                    return char + found
        return None

    # -- fonts -------------------------------------------------------------

    def font_of(self, song: dict) -> str:
        """v1.0.75: the font of a disc, named by its most used "e" (the
        commonest letter; a font's "e" is one shape). Empty while no "e"
        of it is known."""
        counts = Counter(glyph[0] for line in song["lines"]
                         for glyph in line.get("glyphs") or [])
        for key, _n in counts.most_common():
            if self.choice(key)[0] == "e":
                return key[:8]
        return ""

    def gap_for(self, font: str) -> int | None:
        sides = self.gaps.get(font)
        if not sides:
            return None
        return gap_from(sides.get("in", Counter()), sides.get("out", Counter()))

    # -- a whole disc --------------------------------------------------------

    def apply(self, song: dict, vocabulary: Iterable[str] = (),
              lexicon: frozenset | set = frozenset()) -> dict:
        """The words of ``song`` from its glyphs where they are certain.

        Every line gets its words anew (the reader's words are kept under
        ``"ocr"``): an exact word has its text from the glyphs, ``"exact":
        True`` and confidence 100; any other keeps the reader's text (the
        most common reading of the same glyphs on the disc - a chorus is
        read several times). v1.0.75: a word broken in syllables is one
        word with its syllables, directions ("SPEAK:", "Instrumental")
        and backing vocals are marked, the legend's names are read from
        their glyphs. Returns the counts."""
        from . import text_check

        vocabulary = [str(word) for word in vocabulary if word]
        known_words = {_plain(word) for word in vocabulary}
        lyric_words = {text_check.plain(word) for word in vocabulary}
        # v1.0.95: two words of the lyrics the disc wrote as one
        lyric_words |= text_check.joined_pairs(vocabulary)
        seen = text_check.Seen(self.words, SEEN_LEAST)
        # v1.0.75: the word list of the disc's language decides as well
        self._lexicon = lexicon
        # v1.0.77: what a word with an unknown glyph may be filled from
        self._vocab = vocabulary
        self._spoken = self.lang_words.get(song.get("language") or "",
                                           Counter())
        # v1.0.125 (the check of 9 November: 3722 of 6405 discs at 100 %
        # had "te", "litle", "dow" for "the", "little", "down"): two
        # letters that touch are one glyph, learned as one letter
        self._wide = set()
        self._split_text = {}
        wide = wide_glyphs(self, song)
        unknown = {glyph[0] for line in song.get("lines") or []
                   for glyph in line.get("glyphs") or []
                   if glyph[0] not in wide
                   and self.glyph_choice(glyph) == (None, [])}
        split = split_wide(self, song, wide | unknown)
        self._wide, self._split_text = wide, split
        counts_wide = len(self._wide)
        self._char_w = _char_width(self, song)
        try:
            return self._apply(song, vocabulary, known_words, lyric_words,
                               seen, counts_wide)
        finally:
            self._wide = set()
            self._split_text = {}

    def _apply(self, song: dict, vocabulary: list, known_words: set,
               lyric_words: set, seen, counts_wide: int) -> dict:
        from . import text_check

        lexicon = self._lexicon
        font = self.font_of(song)
        song["font"] = font
        gap = self.gap_for(font) or word_gap(
            line.get("glyphs") or [] for line in song["lines"])
        counts = {"glyph_words": 0, "exact_words": 0, "unknown_glyphs": 0,
                  "verified_words": 0, "filled_lyrics": 0,
                  "filled_other": 0, "open_words": 0,
                  "confirmed_words": 0, "checked_words": 0,
                  "wide_glyphs": counts_wide,
                  "split_glyphs": len(self._split_text)}
        unknown: set[str] = set()
        pieces: list[dict] = []
        readings: dict[tuple, Counter] = {}
        built = []
        for line in song["lines"]:
            glyphs = line.get("glyphs") or []
            if not glyphs:
                continue
            if "ocr" not in line:
                line["ocr"] = line.get("words") or []
            ocr = line["ocr"]
            words = []
            for group in words_of(glyphs, gap):
                x0, x1 = group[0][1], group[-1][2]
                starts = [g[3] for g in group if g[3] is not None]
                ends = [g[4] for g in group if g[4] is not None]
                if not starts:
                    continue                  # never sung: no word
                text, exact = self._word(group, known_words)
                holes = []
                for index, glyph in enumerate(group):
                    if self.glyph_choice(glyph) == (None, []):
                        unknown.add(glyph[0])
                        holes.append(index)
                word = {"text": text, "start": min(starts), "end": max(ends),
                        "x0": x0, "x1": x1, "_group": group}
                filled = None if exact else self._fill(group)
                if holes and not exact:
                    # v1.0.104: an unknown piece, kept for analysis (the
                    # letter only when it can be told, never the word)
                    how = filled[1] if filled is not None else "open"
                    final = filled[0] if filled is not None else ""
                    for index in holes:
                        letter = final[index] if len(holes) == 1 and \
                            len(final) == len(group) else ""
                        pieces.append({"glyph": group[index][0],
                                       "shape": self.shapes.get(
                                           group[index][0], ""),
                                       "letter": letter, "how": how})
                if exact:
                    word.update(conf=100.0, exact=True)
                    if self.is_verified(group):
                        word["verified"] = True
                elif filled is not None:
                    # v1.0.77: the word from the lyrics (or a word list)
                    word.update(text=filled[0], filled=filled[1],
                                conf=90.0 if filled[1] == "lyrics" else 50.0,
                                exact=False)
                else:
                    theirs = [w for w in ocr if "x0" in w and min(
                        x1, w["x1"]) - max(x0, w["x0"]) > 0]
                    if theirs:
                        word["text"] = " ".join(
                            w.get("read", w["text"]) for w in theirs)
                        word["conf"] = min(float(w.get("conf", 0))
                                           for w in theirs)
                    else:
                        word["conf"] = 0.0
                    word["exact"] = False
                    shapes = tuple(g[0] for g in group)
                    readings.setdefault(shapes, Counter())[word["text"]] += 1
                words.append(word)
            built.append((line, words))
        heights = [_height(self.shapes.get(g[0])) for line, _w in built
                   for g in line["glyphs"]]
        usual = float(np.median(heights)) if heights else 0.0
        for line, words in built:
            for word in words:
                group = word.pop("_group")
                # v1.0.95: every glyph of it long known - a word that is
                # one letter from the lyrics is then the disc's own typo
                word["_sure"] = bool(word["exact"]) and all(
                    sum(self.votes.get(g[0], Counter()).values())
                    >= TYPO_VOTES or g[0] in self.fixed for g in group)
                if not word["exact"] and not word.get("filled"):
                    word["why"] = "unknown" if any(
                        self.glyph_choice(g) == (None, []) for g in group) \
                        else "twin"
                    common = readings.get(tuple(g[0] for g in group))
                    if common:
                        word["text"] = common.most_common(1)[0][0]
                word["syllables"] = _syllables(group, self)
                parts = word["syllables"] or []
                if word.get("filled") and "".join(
                        part.get("text", "") for part in parts) != \
                        word["text"]:
                    # v1.0.77: the filled word as one syllable
                    word["syllables"] = [{"text": word["text"],
                                          "start": word["start"],
                                          "end": word["end"]}]
            words = [word for word in words if word["text"]]
            line["words"] = _join_broken(words, known_words | set(self.words))
            mine = [_height(self.shapes.get(g[0])) for g in line["glyphs"]]
            small = bool(mine) and usual > 0 and \
                float(np.median(mine)) < SMALL_SHARE * usual
            _mark_line(line, small)
        # a word broken over two lines ("to-" / "morrow")
        lines = [line for line, _w in built]
        for first, second in zip(lines, lines[1:]):
            if first.get("words") and second.get("words") and \
                    first["words"][-1]["text"].endswith("-") and \
                    first["words"][-1]["text"].strip("-"):
                last, nxt = first["words"][-1], second["words"][0]
                joined = last["text"][:-1] + nxt["text"].lstrip("-")
                if _plain(joined) in known_words or self.words.get(
                        _plain(joined)):
                    last["syllables"] = (last.get("syllables") or [
                        {"text": last["text"], "start": last["start"],
                         "end": last["end"]}]) + (nxt.get("syllables") or [
                            {"text": nxt["text"], "start": nxt["start"],
                             "end": nxt["end"]}])
                    last.update(text=joined, end=nxt["end"],
                                exact=bool(last["exact"] and nxt["exact"]))
                    second["words"] = second["words"][1:]
        for line in lines:
            for word in line.get("words") or []:
                counts["glyph_words"] += 1
                if word.get("exact"):
                    counts["exact_words"] += 1
                if word.get("verified"):
                    counts["verified_words"] += 1
                if word.get("filled") == "lyrics":
                    counts["filled_lyrics"] += 1
                elif word.get("filled"):
                    counts["filled_other"] += 1
                elif not word.get("exact"):
                    counts["open_words"] += 1
                # v1.0.78: held against the lyrics and the word lists
                found = text_check.confirmed(word["text"], lyric_words,
                                             lexicon, seen)
                # v1.0.121 (C.3, 9 November: exact words with a "?"
                # between their letters, unconfirmed): a glyph labelled
                # "?" between two letters is the disc's apostrophe
                if not found and word.get("exact") and \
                        _INNER_MARK.search(word["text"]):
                    other = _INNER_MARK.sub(r"\1'\2", word["text"])
                    found = text_check.confirmed(other, lyric_words,
                                                 lexicon, seen)
                    if found:
                        word["text"] = other
                sure = word.pop("_sure", False)
                if not found and sure and len(text_check.plain(
                        word["text"])) >= 5:
                    near = [other for other in lyric_words
                            if text_check._one_apart(
                                text_check.plain(word["text"]), other)]
                    if len(near) == 1:
                        found = "disc_typo"
                if not found:
                    # v1.0.95: words written without their spaces
                    # ("NEEDYOU") are the lyrics' words
                    parts = text_check.split_in_words(word["text"],
                                                      lyric_words)
                    # v1.0.107 (I2): else into the likeliest words of the
                    # lyrics and the word list
                    if not parts and lexicon:
                        parts = text_check.split_by_counts(
                            word["text"], dict.fromkeys(lyric_words, 1),
                            lexicon)
                    if parts:
                        word["text"] = " ".join(parts)
                        found = "lyrics"
                if found:
                    word["confirmed"] = found
                    counts["confirmed_words"] += 1
                else:
                    word.pop("confirmed", None)
                if is_read(word):
                    counts["checked_words"] += 1
        counts["unknown_glyphs"] = len(unknown)
        song["unknown_pieces"] = pieces
        self._legend(song)
        return counts

    def _legend(self, song: dict) -> None:
        """v1.0.75: the names of the legend from their glyphs, where every
        glyph is certain."""
        for code, glyphs in (song.get("legend_glyphs") or {}).items():
            if not glyphs:
                continue
            text = []
            for group in words_of(glyphs, word_gap([glyphs])):
                choices = [self.glyph_choice(glyph) for glyph in group]
                if any(sure is None for sure, _twins in choices):
                    text = []
                    break
                text.append("".join(sure for sure, _twins in choices))
            name = re.sub(r"[^\w '&+-]", "", " ".join(text)).strip()
            if name:
                song.setdefault("singers", {})[code] = name.title()

    def _word(self, group: list, known_words: set[str]
              ) -> tuple[str, bool]:
        """The text of one word from its glyphs, and whether it is exact.

        v1.0.75: a word whose every glyph was checked by hand is marked
        ``verified`` by :meth:`apply` through :meth:`is_verified`; a bar
        that is "I" or "l" is decided by its place first (alone or before
        an apostrophe: "I"; after a small letter: "l"), else by the word;
        of several fitting words one that is far more common wins."""
        choices = [self.glyph_choice(glyph) for glyph in group]
        options = [""]
        exact = True
        for number, (sure, twins) in enumerate(choices):
            if sure is not None:
                options = [option + sure for option in options]
                continue
            if twins:
                placed = _by_place(twins, choices, number)
                if placed:
                    options = [option + placed for option in options]
                else:
                    options = [option + char for option in options
                               for char in twins][:32]
                continue
            exact = False
            options = [option + "?" for option in options]
        if len(options) == 1:
            return options[0], exact
        lexicon = getattr(self, "_lexicon", frozenset())
        fitting = [option for option in options
                   if _plain(option) in known_words
                   or self.words.get(_plain(option))
                   or _plain(option) in lexicon
                   or getattr(self, "_spoken", {}).get(_plain(option))]
        if len(fitting) == 1:
            return fitting[0], exact
        if fitting:
            ranked = sorted(fitting, key=lambda option: self.words.get(
                _plain(option), 0), reverse=True)
            first = self.words.get(_plain(ranked[0]), 0)
            second = self.words.get(_plain(ranked[1]), 0)
            if first >= DOMINANT * max(1, second) and first >= DOMINANT:
                return ranked[0], exact
            return ranked[0], False
        return options[0], False

    def _fill(self, group: list) -> tuple[str, str] | None:
        """v1.0.77 (the owner: "ook buiten de tekenreeks opvangen"): a word
        with glyphs that are not certain, from the words that fit its
        certain glyphs - the lyrics of the song first, then the exact
        words of the other discs, then the word list of the language.
        Only one word may fit; an unknown glyph stands for as many
        characters as its width holds. ``(text, source)`` or ``None``."""
        built = _pattern(self, group, getattr(self, "_char_w", 8.0))
        if built is None:
            return None
        prefix, core, suffix, parts, upper = built
        sources = (("lyrics", [re.sub(r"^\W+|\W+$", "", word)
                               for word in getattr(self, "_vocab", ())]),
                   ("discs", _by_length(self.words)),
                   ("lexicon", _by_length(getattr(self, "_lexicon", ()))))
        for source, words in sources:
            found = set()
            first = parts[0][1][:1].lower() if parts[0][0] == "sure" \
                else ""
            pool = words if isinstance(words, list) else [
                word for size in range(core[1], core[2] + 1)
                for bucket in ([words.get(size, {}).get(first, ())]
                               if first else
                               words.get(size, {}).values())
                for word in bucket]
            for word in pool:
                hit = core[0].fullmatch(word)
                if hit is None:
                    continue
                found.add(_rebuild(parts, hit, upper))
                if len(found) > 1:
                    break
            if len(found) == 1:
                text = prefix + found.pop() + suffix
                if source == "lyrics":
                    self._vote_filled(group, parts, text[len(prefix):
                                                         len(text) -
                                                         len(suffix)])
                return text, source
            if found:
                return None          # more than one fits: to be checked
        return None

    def _vote_filled(self, group: list, parts: list, text: str) -> None:
        """A word the lyrics filled with one unknown glyph votes for it."""
        unknown = [index for index, part in enumerate(parts)
                   if part[0] == "unknown"]
        if len(unknown) != 1:
            return
        at = 0
        for index, part in enumerate(parts):
            if index == unknown[0]:
                rest = sum(len(p[1]) if p[0] == "sure" else 1
                           for p in parts[index + 1:])
                piece = text[at:len(text) - rest]
                if piece:
                    self._vote(group[part[2]], piece, 1)
                return
            at += len(part[1]) if part[0] == "sure" else 1

    def is_verified(self, group: list) -> bool:
        return all(glyph[0] in self.fixed for glyph in group)

    def remember_words(self, song: dict) -> None:
        """The exact words of a disc, for deciding shared shapes later -
        v1.0.75 also per language. v1.0.120: once per disc - a word counts
        the discs it is read on."""
        language = song.get("language") or ""
        found = set()
        for line in song["lines"]:
            for word in line.get("words") or []:
                if word.get("exact") and "?" not in word["text"]:
                    plain = _plain(word["text"])
                    if plain:
                        found.add(plain)
        for plain in found:
            self.words[plain] += 1
            if language:
                self.lang_words.setdefault(language, Counter())[plain] += 1

    def forget_words(self) -> None:
        """v1.0.120: the counted words start afresh (a pass counts them
        again from every disc)."""
        self.words = Counter()
        self.lang_words = {}

    def leftovers(self, songs: Iterable[dict]) -> list[tuple[str, int]]:
        """v1.0.75: the glyphs not known, by how often they occur in
        ``songs`` - the list to work through towards 100 %."""
        found: Counter = Counter()
        for song in songs:
            for line in song["lines"]:
                for glyph in line.get("glyphs") or []:
                    if self.glyph_choice(glyph)[0] is None:
                        found[glyph[0]] += 1
        return found.most_common()


#: v1.0.78: a word read exactly this often on the discs confirms itself.
SEEN_LEAST = 3


#: v1.0.95: a glyph with this many votes is known well enough that a word
#: one letter from the lyrics is the disc's own typo, not a misreading.
TYPO_VOTES = 25


#: v1.0.98 (C.3, 29 October: 3540 words): what a disc shows that is no
#: sung word - a count-in, bar counts, "instrumental", the maker's name or
#: web address. Never a word to check.
SCREEN_TEXT = re.compile(
    r"^(?:\d{1,4}|\d+\s?bars?|i?nstrumental|karaokanta|"
    r"(?:www\.)?[\w-]+\.(?:com|net|org|nl|es|de)|www\..+)$", re.IGNORECASE)


def is_screen_text(word: dict) -> bool:
    text = str(word.get("text", "")).strip()
    return bool(text) and not word.get("confirmed") and \
        bool(SCREEN_TEXT.match(text))


def counts_as_read(word: dict) -> bool:
    """v1.0.98: read (:func:`is_read`) or no sung word at all; v1.0.124:
    a sign on the screen (``sign``, marked by the comparison) neither."""
    return is_read(word) or is_screen_text(word) or bool(word.get("sign"))


#: v1.0.98: punctuation at the end of a word ("me?", "you?!").
_TRAILING = re.compile(r"[?!.,;:\"'”’)]+$")


#: v1.0.121: a "?" between two letters of an exact word.
_INNER_MARK = re.compile(r"([A-Za-z])\?([A-Za-z])")
#: v1.0.121: punctuation at the start of a word ("?Cause", "¿Por").
_LEADING = re.compile(r"^[?¿¡\"'“‘(]+")


def is_read(word: dict) -> bool:
    """v1.0.78 (the owner: "100% bij alles gelezen. Gecheckt tegen
    internet tekst of woordenboeken"): read - exact from the glyphs or
    filled - and confirmed by the lyrics, a word list or the other
    discs."""
    # v1.0.98 (C.3, 29 October: 10682 words like "me?" and "you?", read
    # exactly and confirmed, stood as not read): a "?" stands for an
    # unknown glyph only in a word that is not exact - in an exact word it
    # is the disc's own question mark
    # v1.0.121 (C.3, 9 November: about 3600 exact words like "?Cause",
    # confirmed, stood as not read): the disc's own mark at the start of
    # an exact word is no unknown glyph either; and a word of glyphs that
    # are each one of two letters (I/l) is read when the lyrics confirm
    # the letters it took (about 340 discs had nothing else open)
    text = word.get("text") or ""
    plain = _LEADING.sub("", _TRAILING.sub("", text)) \
        if word.get("exact") else text
    # v1.0.124: an unknown glyph guessed so that the word is the lyrics'
    # word counts the same way (about 4000 words in C.3 of 9 November)
    twin = word.get("why") in ("twin", "unknown") and \
        word.get("confirmed") == "lyrics"
    return bool(text) and "?" not in plain and \
        bool(word.get("exact") or word.get("filled") or twin) and \
        bool(word.get("confirmed"))


#: v1.0.77: an unknown glyph's characters, from its width: between these
#: shares of what the width holds.
FILL_LOW, FILL_HIGH = 0.6, 1.4
#: v1.0.77: a word is only filled with at least this many certain letters.
FILL_LEAST = 2

_LENGTHS: dict[int, tuple] = {}  # id of a list -> (size, index)


#: v1.0.125: a glyph this many times as wide as its letter mostly is on
#: the disc, of a letter seen this often, is two letters that touch ("tt", "th", "ft", "wn").
WIDE_SHARE = 1.6
WIDE_LEAST = 4
#: ... at a height this close to the letter's usual one.
WIDE_HEIGHT = 0.2


def _narrow_usual(found: Counter) -> tuple:
    """v1.0.163 (C.10: "te" for "the" in 11,946 words of discs at 100 %):
    the usual size of a letter is its narrowest size seen at least twice
    at the usual height - on a disc where "th" comes more often than a
    "t" alone, the most common size of "t" was the pair."""
    height = Counter()
    for (_width, high), count in found.items():
        height[high] += count
    common_h = height.most_common(1)[0][0]
    fits = [(width, high) for (width, high), count in found.items()
            if count >= 2 and (not common_h or abs(high - common_h)
                               <= WIDE_HEIGHT * common_h)]
    return min(fits) if fits else found.most_common(1)[0][0]


def wide_glyphs(table, song: dict) -> set:
    """v1.0.125: the glyphs of ``song`` taken for one letter that are far
    wider than that letter mostly is on this disc, at its height (a title
    in bigger letters is not wider) - not the characters checked by
    hand."""
    sizes: dict[str, Counter] = {}
    seen: dict[str, tuple] = {}
    for line in song.get("lines") or []:
        for glyph in line.get("glyphs") or []:
            sure = table.glyph_choice(glyph)[0]
            if sure and len(sure) == 1 and sure.isalpha():
                size = (glyph[2] - glyph[1] + 1,
                        _height(table.shapes.get(glyph[0])))
                sizes.setdefault(sure, Counter())[size] += 1
                seen[glyph[0]] = (sure, size)
    usual = {char: _narrow_usual(found)
             for char, found in sizes.items()
             if sum(found.values()) >= WIDE_LEAST}
    fixed = getattr(table, "fixed", {}) or {}
    out = set()
    for key, (char, (width, height)) in seen.items():
        if char not in usual or key in fixed:
            continue
        common_w, common_h = usual[char]
        if width > WIDE_SHARE * common_w and common_h and \
                abs(height - common_h) <= WIDE_HEIGHT * common_h:
            out.add(key)
    return out


#: v1.0.130: a wide glyph is split into at most this many letters.
SPLIT_MOST = 5
_CANVAS = 80
_BASE = 50


def _canvas(shape: str) -> np.ndarray:
    """A glyph on a sheet of its own, its baseline at a fixed row, so two
    glyphs can be laid over each other."""
    pixels, offset = shape_of(shape)
    height, width = pixels.shape
    sheet = np.zeros((_CANVAS, width), bool)
    top = max(0, min(_CANVAS - height, _BASE + offset))
    sheet[top:top + height, :] = pixels[:_CANVAS]
    return sheet


def peel(wide: np.ndarray, letters: Sequence) -> set:
    """The ways ``wide`` (:func:`_canvas`) is made of ``letters``
    (``(char, canvas)``) side by side, from left to right: every letter
    must lie on it pixel for pixel - a disc draws a letter the same way
    every time - but for the column where two letters meet; a letter may
    lie a column over the one before it or a column apart. At most four
    ways are looked for."""
    width = wide.shape[1]
    found: set = set()

    def walk(x: int, text: str) -> None:
        if len(found) > 3 or len(text) > SPLIT_MOST:
            return
        if x >= width - 1:
            if len(text) >= 2:
                found.add(text)
            return
        for char, letter in letters:
            size = letter.shape[1]
            if x + size > width + 1:
                continue
            part = wide[:, x:x + size]
            if part.shape[1] < size:
                part = np.concatenate([part, np.zeros(
                    (_CANVAS, size - part.shape[1]), bool)], axis=1)
            inner = slice(1 if x > 0 else 0,
                          size - 1 if x + size < width else size)
            if inner.stop - inner.start < 2:
                inner = slice(0, size)      # a narrow letter: all of it
            if np.logical_xor(part[:, inner], letter[:, inner]).any():
                continue
            for step in (size, size - 1, size + 1):
                if step >= 2:
                    walk(x + step, text + char)

    walk(0, "")
    return found


def letter_library(table, song: dict, leave: set = frozenset()) -> list:
    """The certain single letters of ``song`` as ``(char, canvas)``, one
    per glyph, without the glyphs in ``leave``."""
    letters: dict = {}
    for line in song.get("lines") or []:
        for glyph in line.get("glyphs") or []:
            key = glyph[0]
            if key in leave or key in letters or key not in table.shapes:
                continue
            sure = table.choice(key)[0]
            if sure and len(sure) == 1 and sure.isalpha():
                letters[key] = (sure, _canvas(table.shapes[key]))
    return list(letters.values())


def word_by_split(table, glyphs: Sequence, library: Sequence,
                  wanted: str) -> bool:
    """Do the glyphs of a word spell ``wanted`` (letters only, lower
    case) when each may also be read as the letters it is made of
    (:func:`peel`)? Only when no other spelling of them does."""
    import itertools

    ways = []
    for glyph in glyphs:
        found = set()
        sure, twins = table.choice(glyph[0])
        if sure:
            found.add(sure)
        found.update(twins)
        if glyph[0] in table.shapes and library:
            found.update(peel(_canvas(table.shapes[glyph[0]]), library))
        if not found:
            return False
        ways.append(sorted(found))
    count = 1
    for way in ways:
        count *= len(way)
    if count > 64:
        return False
    spelled = {"".join(char for char in "".join(combo).lower()
                       if char.isalnum())
               for combo in itertools.product(*ways)}
    return wanted in spelled


def split_wide(table, song: dict, wide: set) -> dict:
    """v1.0.130 (the owner, 10 November: where letters have melted
    together, try letters at the left and at the right of the glyph): the
    wide glyphs of ``song`` that are made of the disc's own certain letters
    in one way only - ``{key: letters}``. Measured on 3200 discs: of 24103
    words the disc read shorter than its lyrics 68 % became the lyrics'
    word, 0.7 % something else (mostly "I"/"l" and other spellings)."""
    if not wide:
        return {}
    library = letter_library(table, song, wide)
    out = {}
    for key in wide:
        if key not in table.shapes or not library:
            continue
        found = peel(_canvas(table.shapes[key]), library)
        if len(found) == 1:
            out[key] = next(iter(found))
    return out


def _char_width(table, song: dict) -> float:
    """The usual width of one character on the disc, from its certain
    one-character glyphs."""
    widths = []
    for line in song.get("lines") or []:
        for glyph in line.get("glyphs") or []:
            sure = table.glyph_choice(glyph)[0]
            if sure and len(sure) == 1 and sure.isalnum():
                widths.append(glyph[2] - glyph[1] + 1)
    return float(np.median(widths)) if widths else 8.0


def _pattern(table, group: list, char_w: float):
    """The pattern of a word whose glyphs are not all certain: the
    punctuation around it, the compiled core with its least and most
    characters, the parts (``sure``/``twin``/``unknown``) and whether its
    letters are capitals. ``None`` when too little is certain."""
    parts = []
    for index, glyph in enumerate(group):
        sure, twins = table.glyph_choice(glyph)
        if sure is not None:
            parts.append(("sure", sure, index))
        elif twins:
            parts.append(("twin", "".join(twins), index))
        else:
            width = (glyph[2] - glyph[1] + 1) / max(1.0, char_w)
            low = max(1, int(width * FILL_LOW))
            high = max(low, int(round(width * FILL_HIGH)))
            parts.append(("unknown", (low, min(high, low + 3)), index))
    if all(part[0] == "sure" for part in parts):
        return None
    letters = "".join(part[1] for part in parts if part[0] == "sure")
    if sum(char.isalpha() for char in letters) < FILL_LEAST:
        return None
    prefix = suffix = ""
    while parts and parts[0][0] == "sure" and not re.search(
            r"\w", parts[0][1]):
        prefix += parts.pop(0)[1]
    while parts and parts[-1][0] == "sure" and not re.search(
            r"\w", parts[-1][1]):
        suffix = parts.pop()[1] + suffix
    if not parts:
        return None
    regex, least, most = "", 0, 0
    for kind, value, _index in parts:
        if kind == "sure":
            regex += re.escape(value)
            least += len(value)
            most += len(value)
        elif kind == "twin":
            regex += "([" + "".join(re.escape(c) for c in value) + "])"
            least += 1
            most += 1
        else:
            regex += "(.{%d,%d})" % value
            least += value[0]
            most += value[1]
    capitals = [char for char in letters if char.isalpha()]
    upper = len(capitals) >= 2 and all(char.isupper() for char in capitals)
    return (prefix, (re.compile(regex, re.IGNORECASE), least, most),
            suffix, parts, upper)


def _rebuild(parts: list, hit, upper: bool) -> str:
    """The word as the disc has it: its certain glyphs, and what the
    fitting word puts in the other places."""
    out, number = "", 0
    for kind, value, _index in parts:
        if kind == "sure":
            out += value
            continue
        number += 1
        piece = hit.group(number)
        if kind == "twin":
            same = [c for c in value if c == piece] or \
                [c for c in value if c.lower() == piece.lower()]
            piece = same[0] if same else piece
        elif upper:
            piece = piece.upper()
        out += piece
    return out


def _by_length(words) -> dict[int, dict]:
    """A word list by length and first letter (kept per list)."""
    key = id(words)
    size = len(words)
    kept = _LENGTHS.get(key)
    if kept is not None and kept[0] == size:
        return kept[1]
    out: dict[int, dict] = {}
    for word in words:
        out.setdefault(len(word), {}).setdefault(
            word[:1].lower(), []).append(word)
    found = {length: {first: tuple(items) for first, items in
                      by_first.items()} for length, by_first in out.items()}
    _LENGTHS[key] = (size, found)
    return found


def _height(shape: str | None) -> int:
    if not shape:
        return 0
    return int(shape.split(",", 1)[0])


def _distance(a: np.ndarray, b: np.ndarray) -> int:
    """Pixels that differ between two shapes laid over each other at
    their top left (sizes may differ by one)."""
    height, width = max(a.shape[0], b.shape[0]), max(a.shape[1], b.shape[1])
    one = np.zeros((height, width), bool)
    two = np.zeros((height, width), bool)
    one[:a.shape[0], :a.shape[1]] = a
    two[:b.shape[0], :b.shape[1]] = b
    return int((one ^ two).sum())


def _by_place(twins: list[str], choices: list, number: int) -> str | None:
    """A capital I or a small l by its place in the word."""
    if not set(twins) <= {"I", "l"}:
        return None
    if len(choices) == 1:
        return "I"
    before = choices[number - 1][0] if number else None
    after = choices[number + 1][0] if number + 1 < len(choices) else None
    if number == 0 and after in ("'", "’"):
        return "I"
    if before and before.isalpha() and before.islower():
        return "l"
    if before and before.isalpha() and before.isupper() and \
            (after is None or (after.isalpha() and after.isupper())):
        return "I"                          # a word in capitals
    return None


def _syllables(group: list, table: "Table") -> list[dict] | None:
    """The syllables of a word whose letters are cut by hyphens
    ("to-mor-row"): one per piece, with its time."""
    pieces, current = [], []
    for glyph in group:
        sure, _twins = table.glyph_choice(glyph)
        if sure == "-" and current:
            pieces.append(current)
            current = []
        elif sure != "-":
            current.append(glyph)
    if current:
        pieces.append(current)
    if len(pieces) < 2:
        return None
    out = []
    for piece in pieces:
        starts = [g[3] for g in piece if g[3] is not None]
        ends = [g[4] for g in piece if g[4] is not None]
        if not starts:
            return None
        out.append({"start": min(starts), "end": max(ends),
                    "glyphs": len(piece)})
    return out


def _join_broken(words: list[dict], known: set[str]) -> list[dict]:
    """Syllables sung apart become one word again: "to-mor-row" (one
    piece) and "to- mor- row" (pieces with gaps) are "tomorrow", when
    that is a known word; a real compound ("rock-n-roll") stays."""
    out: list[dict] = []
    number = 0
    while number < len(words):
        word = words[number]
        text = word["text"]
        if "-" in text.strip("-") and word.get("syllables"):
            joined = text.replace("-", "")
            if _plain(joined) in known and text.lower() not in known:
                word["text"] = joined
        # "to-" "mor-" "row": the pieces up to one without a hyphen
        chain = [word]
        while chain[-1]["text"].endswith("-") and \
                chain[-1]["text"].strip("-") and \
                number + len(chain) < len(words) and len(chain) < 8:
            chain.append(words[number + len(chain)])
        if len(chain) > 1:
            joined = "".join(piece["text"].strip("-") for piece in chain)
            if _plain(joined) in known:
                merged = dict(chain[0])
                merged["syllables"] = [
                    syllable for piece in chain for syllable in (
                        piece.get("syllables") or [
                            {"start": piece["start"], "end": piece["end"]}])]
                merged.update(text=joined, end=chain[-1]["end"],
                              x1=chain[-1].get("x1", merged.get("x1")),
                              exact=all(p.get("exact") for p in chain))
                out.append(merged)
                number += len(chain)
                continue
        out.append(word)
        number += 1
    for word in out:
        if not word.get("syllables"):
            word.pop("syllables", None)
    return out


# ---------------------------------------------------------------------------
# Characters checked by hand (v1.0.75)
# ---------------------------------------------------------------------------

LABELS = "glyph_labels.json"


def load_labels(folder: Path) -> dict[str, str]:
    """The characters checked by hand: ``{key: char}`` from
    ``glyph_labels.json`` beside the table (kept apart from it: the
    program writes the table, only the owner and the check write this)."""
    try:
        data = json.loads((Path(folder) / LABELS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    labels = data.get("labels", data) if isinstance(data, dict) else {}
    return {str(k): str(v) for k, v in labels.items() if v}


def save_labels(folder: Path, labels: dict[str, str]) -> Path:
    path = Path(folder) / LABELS
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps({"labels": dict(sorted(labels.items()))},
                                ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(path)
    return path


def table_path(folder: Path) -> Path:
    return Path(folder) / TABLE
