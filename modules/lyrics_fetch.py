"""Reference lyrics for the video trial, fetched from lyrics sites (v1.0.30).

The karaoke videos of the trial are of songs the owner also has as
projects, and what a video shows is measured against the real text of the
song. That text is looked up on the sites the owner chose in the settings
(:mod:`modules.lyrics_sites`) and the sites are compared with one another: a page
that turns out to be another song, or a text another site does not
recognise, is left out, and the text the rest agrees on is the reference.

Everything fetched stays on the owner's computer, in ``cache/
reference_lyrics`` - a folder the GitHub export never takes. The texts are
the property of the songwriters; they are only there to measure with, and
keeping them local is the owner's responsibility (his own words).

Nothing of the sites is known by heart: a page is read with what its
markup gives (Genius marks its lyrics, AZLyrics puts them behind a
comment) and, when that gives nothing, with the one thing every lyrics page
has - a long run of short lines. The fetching itself is handed over
(``fetch``), so the tests run on pages they make themselves.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

from . import site_pace
from .translations import t

logger = logging.getLogger(__name__)

#: The sites asked when no choice is given (v1.0.75: the owner's choice in
#: the settings is asked, :func:`fetch_reference`; this is what is left
#: when the settings cannot be read).
SOURCES = ("songteksten", "genius", "lrclib")
_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = _ROOT / "cache" / "reference_lyrics"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TIMEOUT_S = 20.0
#: Seconds between two requests to the same site: polite, and fewer refusals.
PAUSE_S = 1.5
#: v1.0.267 (10 December: rounds of C.15/C.17 hung 15 minutes in QQ Music
#: and YouTube Music until the watch stopped them): a site gets this long
#: for one song, search and page together ...
SITE_DEADLINE_S = 60.0
#: ... and a site that ran out of time is left out this long on this
#: computer (asked again afterwards; the song is asked again for it then).
SLOW_SKIP_S = 1800.0
#: v1.0.267: every way of asking for one song together
#: (:func:`fetch_reference`) at most this long.
SONG_BUDGET_S = 120.0
#: v1.0.267: per computer and site how it answers (asked, found, empty,
#: failed, out of time, seconds), beside the cache.
HEALTH_FILE = "_sites.json"
#: A text that resembles the others this much (0-100) belongs to the same song.
SAME_SONG = 60.0
#: The shortest text that can be a song.
MIN_LINES = 6
#: Lines longer than this are not sung lines (menus, sentences of the site).
MAX_LINE = 110

Fetch = Callable[[str], str]


class FetchError(Exception):
    """A page could not be fetched; ``status`` the web answer's code
    (v1.0.111: 503/429 = the site is busy, asked once more later)."""

    def __init__(self, message: str = "", status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class Reference:
    """The text of a song as the sites agree on it."""

    artist: str
    title: str
    lines: list[str]
    sources: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    #: How well the sources that were kept agree (0-100); 100 for one.
    agreement: float = 100.0
    #: v1.0.42 (B716): the text of every site that was kept, by site.
    versions: dict = field(default_factory=dict)
    #: The sites that were asked (also those that gave nothing).
    asked: list = field(default_factory=list)
    #: What chose the text when the versions differ ("" = the sites
    #: among themselves, else "ocr" or "whisper"), and the score of each.
    chosen_by: str = ""
    scores: dict = field(default_factory=dict)
    #: The site the sites among themselves agreed on, before the evidence.
    sites_choice: str = ""
    #: v1.0.327: every site's hit was held against the name of the song.
    checked: bool = False
    #: v1.0.327: sites that gave an error (when), asked again after
    #: :data:`NOTHING_DAYS`.
    failed: dict = field(default_factory=dict)
    #: Fetched just now, not read from what was kept (never kept itself).
    fresh: bool = False

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def words(self) -> list[str]:
        return normal_words(self.text)

    def as_dict(self) -> dict:
        return {"artist": self.artist, "title": self.title,
                "sources": self.sources, "dropped": self.dropped,
                "agreement": round(self.agreement, 1), "lines": self.lines,
                "asked": self.asked, "chosen_by": self.chosen_by,
                "scores": self.scores, "sites_choice": self.sites_choice,
                "checked": self.checked, "failed": self.failed}


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------

def vocabulary(key: str) -> str:
    """The words of ``key`` in every language of the translation table,
    as one regex alternative (longest first): the names of songs and
    videos come in any language, so all of them count. The words live in
    the table, not in the code."""
    from .translations import TRANSLATIONS

    words = {word.strip().lower() for table in TRANSLATIONS.values()
             for word in str(table.get(key, "")).split("|") if word.strip()}
    return "|".join(re.escape(word).replace(r"\ ", r"\s+")
                    for word in sorted(words, key=lambda w: (-len(w), w)))


_NOISE = re.compile(
    r"\s*[\(\[][^\)\]]*(" + vocabulary("words_title_noise")
    + r")[^\)\]]*[\)\]]", re.I)
_TRAIL = re.compile(r"\s+(" + vocabulary("words_title_trail") + r")\s*$",
                    re.I)


def clean_title(raw: str) -> tuple[str, str]:
    """(artist, title) of what a file or a tag calls a song: the brackets
    that say "(Official Video)" and the like go; "Artist - Title" is split;
    without a dash the artist is empty."""
    from .filesystem import without_pictures

    text = without_pictures(raw).strip('"')
    for _ in range(3):
        before = text
        text = _NOISE.sub("", text)
        text = _TRAIL.sub("", text)
        if text == before:
            break
    # v1.0.51: a tag cut off inside its bracket ("[Official Video"), and
    # a part that is only such words ("Title - Artist - Official Audio")
    noise = re.compile(r"(" + vocabulary("words_title_noise") + r")", re.I)
    open_end = re.search(r"\s*[\(\[][^\)\]]*$", text)
    if open_end and noise.search(open_end.group(0)):
        text = text[:open_end.start()]
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s+", text) if p.strip()
             and not (noise.search(p) and len(noise.sub("", p).split()) <= 1)]
    if len(parts) >= 2:
        return parts[0], " - ".join(parts[1:])
    return "", text.strip()


def slug(text: str, keep: str = "-") -> str:
    """``Band One & Friends`` -> ``band-one-friends``."""
    plain = unicodedata.normalize("NFKD", str(text)).encode(
        "ascii", "ignore").decode()
    plain = re.sub(r"[^a-zA-Z0-9]+", keep, plain.lower())
    return plain.strip(keep)


def normal_words(text: str) -> list[str]:
    """The words of a text for comparing: lower case, no accents, no
    punctuation."""
    plain = unicodedata.normalize("NFKD", str(text).lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9']+", plain.replace("’", "'"))


def _title_words(text: str) -> set[str]:
    return {w for w in normal_words(text) if len(w) > 1}


# ---------------------------------------------------------------------------
# Reading a page
# ---------------------------------------------------------------------------

_SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header",
              "aside", "form", "select", "button", "svg", "iframe"}
_SKIP_NAMES = re.compile(
    r"menu|nav|footer|sidebar|related|share|cookie|comment|advert|promo|"
    r"social|breadcrumb|header|toolbar|popup|modal", re.I)
_BREAKS = {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "section",
           "article", "blockquote", "ul", "ol", "table"}


_VOID = {"br", "img", "hr", "input", "meta", "link", "wbr", "source"}


class _Text(HTMLParser):
    """The text of a page, one line per line break of the markup. Parts
    that are no content (menus, scripts) are skipped; ``only`` limits the
    text to what sits inside an element that has that attribute."""

    def __init__(self, only: tuple[str, str] | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.only = only
        self.lines: list[str] = [""]
        #: open elements: (tag, skips, holds) - closed by name, so markup
        #: that leaves a tag open does not swallow the rest of the page
        self._stack: list[tuple[str, bool, bool]] = []
        self._skips = 0
        self._holds = 0

    def _newline(self) -> None:
        if self.lines[-1] != "":
            self.lines.append("")

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in _BREAKS:
            self._newline()
        if tag in _VOID:
            return
        label = f"{data.get('class') or ''} {data.get('id') or ''}"
        skips = (tag in _SKIP_TAGS or bool(_SKIP_NAMES.search(label))
                 or data.get("data-exclude-from-selection") == "true")
        holds = bool(self.only and data.get(self.only[0]) == self.only[1])
        self._stack.append((tag, skips, holds))
        self._skips += skips
        self._holds += holds

    def handle_startendtag(self, tag, attrs):
        if tag in _BREAKS:
            self._newline()

    def handle_endtag(self, tag):
        if tag in _BREAKS:
            self._newline()
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                for _, skips, holds in self._stack[index:]:
                    self._skips -= skips
                    self._holds -= holds
                del self._stack[index:]
                break

    def handle_data(self, data):
        if self._skips or (self.only and not self._holds):
            return
        self.lines[-1] += data.replace("\xa0", " ")

    def result(self) -> list[str]:
        return [re.sub(r"[ \t]+", " ", line).strip() for line in self.lines]


#: v1.0.232 (the owner, 4 December: a song's text should be written out
#: whole - "chorus x2" and the like are filled in by the program). The
#: words of the marks live in the translation table, in every language:
#: ``words_song_part`` (chorus, verse ...), ``words_repeat`` (repeat ...),
#: ``words_to_the_end`` (to fade ...).
_TIMES = r"(?:\(?\s*(?:x\s*(?P<t1>\d+)|(?P<t2>\d+)\s*x)\s*\)?)"
_LINE_TIMES = re.compile(r"^(?P<text>.*\w.*?)\s*[\[(]?\s*(?:x\s*(?P<a>\d)"
                         r"|(?P<b>\d)\s*x)\s*[\])]?\s*$", re.I)
_MARKS: dict = {}


def _marks() -> tuple:
    """``(heading, repeat, any mark)`` as regexes, made once."""
    if not _MARKS:
        part = vocabulary("words_song_part") or "chorus"
        again = vocabulary("words_repeat") or "repeat"
        end = vocabulary("words_to_the_end") or "to fade"
        _MARKS["heading"] = re.compile(
            rf"^\W*(?:(?:{again})\s+)?(?P<part>{part})(?:\s*(?P<num>\d+))?"
            rf"\b[^\w]*(?:{_TIMES})?\W*$", re.I)
        _MARKS["repeat"] = re.compile(
            rf"^\W*(?:{again})\b(?:\s+(?:{end}))?\s*(?:\d+)?\W*"
            rf"(?:{_TIMES})?\W*$", re.I)
        _MARKS["any"] = re.compile(
            rf"(?im)^\W*(?:(?:{again})\b.*|(?:{part})\b[^a-z]{{0,12}})$"
            r"|(?:\(?\s*(?:x\s*\d|\d\s*x)\s*\)?\s*$)")
        _MARKS["chorus"] = {word for word in vocabulary(
            "words_chorus").split("|") if word} or {"chorus"}
    return _MARKS["heading"], _MARKS["repeat"], _MARKS["any"]


def has_marks(text: str) -> bool:
    return bool(_marks()[2].search(str(text)))


def _times(found) -> int:
    """How often a mark says (``x2``, ``2x``); once when it says none."""
    for name in ("t1", "t2", "a", "b"):
        if name in found.re.groupindex and found.group(name):
            return max(1, min(8, int(found.group(name))))
    return 1


def _part_name(found) -> str:
    part = re.sub(r"\W", "", found.group("part").lower())
    _marks()
    if part in _MARKS["chorus"]:
        part = "chorus"
    return part + (found.group("num") or "")


def expand_repeats(lines: list[str]) -> tuple[list[str], int]:
    """The text written out whole: a heading over a part ("[Chorus]",
    "Refrein:") names that part; a heading with nothing under it, or
    "Repeat chorus", "Refrein 2x", is that part again (as often as it
    says); "Repeat" / "(repeat)" the part just before; "line (x2)" the
    line twice. Returns the lines and how many marks could not be filled
    in (a part never written out)."""
    _heading, _repeat, _any = _marks()
    parts: dict[str, list[str]] = {}
    open_marks = 0
    out: list[str] = []
    index = 0
    lines = [str(line) for line in lines]

    def block_after(at: int) -> list[str]:
        found = []
        while at < len(lines) and lines[at].strip() and (
                len(lines[at]) > 120 or not (
                    _heading.match(lines[at].strip()) or
                    _repeat.match(lines[at].strip()))):
            found.append(lines[at])
            at += 1
        return found

    while index < len(lines):
        line = lines[index].strip()
        if len(line) > 120:
            # no mark - and the line patterns would take long on a page
            out.append(lines[index])
            index += 1
            continue
        heading = _heading.match(line) if line else None
        repeat = _repeat.match(line) if line and not heading else None
        if heading:
            name = _part_name(heading)
            times = _times(heading)
            under = block_after(index + 1)
            if under and not re.match(
                    rf"^\W*(?:{vocabulary('words_repeat') or 'repeat'})\b",
                    line, re.I):
                parts[name] = under
                if name.startswith("chorus"):
                    parts.setdefault("chorus", under)
                for _ in range(times):
                    out.extend(under)
                    out.append("")
                index += 1 + len(under)
                continue
            again = parts.get(name) or (parts.get("chorus") if
                                        name.startswith("chorus") else None)
            if again:
                for _ in range(times):
                    out.extend(again)
                    out.append("")
            else:
                open_marks += 1
            index += 1
            continue
        if repeat:
            times = _times(repeat)
            # the stanza just written
            back = list(out)
            while back and not back[-1].strip():
                back.pop()
            start = len(back)
            while start > 0 and back[start - 1].strip():
                start -= 1
            last = back[start:]
            if last:
                for _ in range(times):
                    out.extend(last)
                    out.append("")
            else:
                open_marks += 1
            index += 1
            continue
        doubled = _LINE_TIMES.match(line) if line else None
        if doubled and not WORDS_ONLY_DIGITS.match(doubled.group("text")):
            text = doubled.group("text").rstrip(" ([")
            out.extend([text] * _times(doubled))
            index += 1
            continue
        if line:
            out.append(lines[index])
            index += 1
            continue
        out.append(lines[index])
        index += 1
    return out, open_marks


WORDS_ONLY_DIGITS = re.compile(r"^\W*\d*\W*$")


def _tidy(lines: list[str]) -> list[str]:
    """Section marks ("[Chorus]"), runs of blank lines and the edges go.
    v1.0.232: written out whole first (:func:`expand_repeats`)."""
    lines, _open = expand_repeats(lines)
    out: list[str] = []
    for line in lines:
        if re.fullmatch(r"\[[^\]]*\]", line):
            continue
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


_DOMAIN = re.compile(r"\b[\w-]+\.(?:net|com|nl|org|de|fr|es|be|co\.uk|"
                     r"io|info)\b", re.I)


#: v1.0.243 (7 December: 15,331 texts of a Dutch site and 6,409 chosen
#: ones began with "17 jaar geleden toegevoegd" / "door <name>" and ended
#: with "... voor het laatst gewijzigd"): a site's own lines at the top or
#: the bottom of a text, and the short name line under the first.
SITE_EDGE = 4


def site_lines(lines: list[str]) -> list[str]:
    """The text without the lines a site puts at its top and bottom
    (``words_lyrics_site_noise``; a line of 3 words at most beginning with
    ``words_lyrics_site_by`` right after one at the top)."""
    noise = vocabulary("words_lyrics_site_noise")
    if not noise:
        return list(lines)
    noise_re = re.compile(rf"(?<!\w)(?:{noise})(?!\w)", re.I)
    by = vocabulary("words_lyrics_site_by")
    by_re = re.compile(rf"(?:{by})\s", re.I) if by else None
    filled = [n for n, line in enumerate(lines) if str(line).strip()]
    edge = set(filled[:SITE_EDGE] + filled[-SITE_EDGE:])
    drop = set()
    for place, n in enumerate(filled):
        if n not in edge:
            continue
        text = str(lines[n]).strip()
        if noise_re.search(text) and len(normal_words(text)) <= 8:
            drop.add(n)
            after = filled[place + 1] if place + 1 < len(filled) else None
            following = str(lines[after]).strip() if after is not None \
                else ""
            if by_re is not None and after in edge and \
                    by_re.match(following + " ") and \
                    len(following.split()) <= 3:
                drop.add(after)
    return [line for n, line in enumerate(lines) if n not in drop]


def clean_text(lines: list[str], artist: str = "",
               title: str = "") -> list[str]:
    """v1.0.44 (B727): what a site puts around a song's text goes - a line
    that names a web site ("Songteksten.net - Songtekst: ...", its
    permission notice), "... Lyrics | Genius Lyrics", a line that is just
    the artist and the title, section marks, and the phrases sites add
    (``words_lyrics_site_noise`` in every language)."""
    noise = vocabulary("words_lyrics_site_noise")
    noise_re = re.compile(rf"(?<!\w)(?:{noise})(?!\w)", re.I) \
        if noise else None
    lines, _open = expand_repeats(site_lines(list(lines)))
    names = {"".join(normal_words(f"{artist} {title}")),
             "".join(normal_words(f"{title} {artist}")),
             "".join(normal_words(title))} - {""}
    out: list[str] = []
    for line in lines:
        text = str(line).strip()
        if text and (_DOMAIN.search(text) or re.search(r"\|\s*genius",
                                                        text, re.I)
                     or re.fullmatch(r"\[[^\]]*\]", text)
                     or (noise_re is not None and noise_re.search(text)
                         and len(normal_words(text)) <= 8)
                     or "".join(normal_words(text)) in names):
            continue
        if not text and (not out or not out[-1]):
            continue
        out.append(text)
    while out and not out[-1]:
        out.pop()
    return out


def densest_run(lines: list[str]) -> list[str]:
    """The longest stretch of short lines in a page: what lyrics are on a
    page. A line that is too long to be sung ends a stretch; a blank line
    does not."""
    best: list[str] = []
    best_score = 0
    run: list[str] = []
    for line in lines + ["x" * (MAX_LINE + 1)]:
        if len(line) > MAX_LINE:
            score = sum(1 for item in run if item)
            if score > best_score:
                best, best_score = run, score
            run = []
        else:
            run.append(line)
    return _tidy(best)


class Text(str):
    """v1.0.136: what a finder gives when it has the lyrics themselves (a
    service answering with data), not the address of a page."""


def parse_generic(html: str) -> list[str]:
    parser = _Text()
    parser.feed(html)
    return densest_run(parser.result())


def parse_lrclib(raw: str) -> list[str]:
    """LRCLIB answers with data, not a page: its plain text (B715)."""
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(data, dict) or data.get("instrumental"):
        return []
    text = str(data.get("plainLyrics") or "")
    if not text and data.get("syncedLyrics"):
        text = re.sub(r"\[[0-9:.]+\]\s*", "", str(data["syncedLyrics"]))
    return [line.strip() for line in text.splitlines()]


def parse_lyrics(source: str, html: str) -> list[str]:
    """The lines of the lyrics on a page of ``source``; what the markup of
    the site gives, and failing that the densest run of short lines."""
    if source == "lrclib":
        lines = parse_lrclib(html)
        return lines if sum(1 for line in lines if line) >= MIN_LINES else []
    # v1.0.46 (B735): the readers of particular sites are private parts
    from . import plugins

    specific = plugins.registry().parsers.get(source)
    lines = specific(html) if specific else []
    if sum(1 for line in lines if line) < MIN_LINES:
        lines = parse_generic(html)
    return lines if sum(1 for line in lines if line) >= MIN_LINES else []


# ---------------------------------------------------------------------------
# Finding the page of a song
# ---------------------------------------------------------------------------

#: v1.0.327: how alike a hit's title and artist are to the song's, at
#: least (0-100).
NAME_ALIKE = 80.0


def _bare_name(text: str) -> str:
    return " ".join(normal_words(re.sub(r"[\(\[][^\)\]]*[\)\]]", " ",
                                        str(text or ""))))


def _alike(artist: str, title: str, hit_title: str,
           hit_artists: list[str]) -> float:
    from rapidfuzz import fuzz

    wanted, asked = _bare_name(title), _bare_name(artist)
    if not wanted:
        return 0.0
    # "Song - Remastered 2009" is "Song"
    titles = {_bare_name(hit_title),
              _bare_name(str(hit_title or "").split(" - ")[0])} - {""}
    by_title = max((fuzz.ratio(wanted, name) for name in titles), default=0.0)
    if not asked:
        # asked without an artist: the title alone, or the artist's name
        # stands in it ("give me a moment some singer")
        return max([by_title] + [fuzz.token_sort_ratio(
            wanted, f"{name} {_bare_name(who)}")
            for name in titles for who in hit_artists])
    by_artist = max(
        (fuzz.token_set_ratio(asked, _bare_name(name))
         for name in hit_artists if _bare_name(name)), default=0.0)
    return min(by_title, by_artist)


def same_song(artist: str, title: str, hit_title: str,
              hit_artists: list[str]) -> float:
    """v1.0.327: how well a site's hit bears the name of the song (0 when
    it is another one). Measured on 157 carnival songs, 25 December: of the
    lyrics under a hit whose title and artist both match 179 of 187 were
    what was sung; of the other hits 48 of 176. YouTube Music and QQ Music
    took their first hit whatever it was called. The names may stand the
    other way round."""
    found = max(_alike(artist, title, hit_title, hit_artists),
                _alike(title, artist, hit_title, hit_artists)
                if artist else 0.0)
    return found if found >= NAME_ALIKE else 0.0


def best_named(hits: list[tuple], artist: str, title: str):
    """The first of each ``(what, title, artists)`` that bears the song's
    name best, or None (the site's own order between equals)."""
    scored = [(same_song(artist, title, name, people), -at, what)
              for at, (what, name, people) in enumerate(hits)]
    top = max(scored, key=lambda item: item[:2], default=None)
    return top[2] if top is not None and top[0] else None


def _match_score(url_or_text: str, artist: str, title: str) -> float:
    """How well a link or a hit belongs to the song: the share of the words
    of the title (and of the artist, half as much) that it holds; v1.0.327:
    nothing without the whole title and half the artist's name."""
    words = set(normal_words(url_or_text.replace("-", " ").replace("/", " ")))
    wanted = _title_words(title)
    if not wanted:
        return 0.0
    score = len(wanted & words) / len(wanted)
    people = _title_words(artist)
    if people:
        held = len(people & words) / len(people)
        if score < 1.0 or held < 0.5:
            return 0.0
        score += 0.5 * held
    return score


def _best(candidates: list[tuple[str, str]], artist: str,
          title: str) -> str | None:
    """The url among (url, text) pairs that suits the song best, if one does
    well enough."""
    scored = sorted(((_match_score(f"{text} {url}", artist, title), url)
                     for url, text in candidates), reverse=True)
    if scored and scored[0][0] >= 0.99:
        return scored[0][1]
    return None


#: v1.0.51: LRCLIB's versions of a song differ in length (a remix, the long
#: version, the video's); the one within this many seconds of the
#: original is the one whose times belong to it.
DURATION_S = 3.0


def lrclib_hits(artist: str, title: str, fetch: Fetch) -> list[dict]:
    """Every LRCLIB hit for the song: asked by artist and title, and as
    free text (v1.0.51: an empty artist or a spelling LRCLIB does not
    match still finds it)."""
    queries = []
    if artist:
        queries.append({"track_name": title, "artist_name": artist})
    queries.append({"q": f"{artist} {title}".strip()})
    found: dict = {}
    failed: Exception | None = None
    for query in queries:
        try:
            hits = json.loads(lrclib_fetch(
                fetch, "https://lrclib.net/api/search?"
                + urllib.parse.urlencode(query)))
        except Exception as exc:  # noqa: BLE001 - the other may answer
            failed = exc
            continue
        for hit in hits if isinstance(hits, list) else ():
            if isinstance(hit, dict) and "id" in hit and \
                    not hit.get("instrumental"):
                found.setdefault(hit["id"], hit)
    if not found and isinstance(failed, FetchError):
        # v1.0.111: LRCLIB did not answer - not the same as nothing found
        raise failed
    return list(found.values())


#: v1.0.111: LRCLIB busy (503) or asking for calm (429): once more after.
BUSY = (429, 503)
BUSY_WAIT_S = 30.0


def lrclib_fetch(fetch: Fetch, url: str) -> str:
    """One question to LRCLIB; when it is busy, asked once more after
    :data:`BUSY_WAIT_S` (v1.0.111)."""
    try:
        return fetch(url)
    except FetchError as exc:
        if exc.status not in BUSY:
            raise
    time.sleep(BUSY_WAIT_S)
    return fetch(url)


def lrclib_page(artist: str, title: str, fetch: Fetch,
                duration: float | None = None) -> str | None:
    """LRCLIB: an open lyrics database with a search for programs, often
    with a time per line (B715). The address of the best hit's data:
    v1.0.51, with ``duration`` (the original's length) the timed version
    of that length first."""
    return _lrclib_choose(lrclib_hits(artist, title, fetch), artist, title,
                          duration)


def _lrclib_choose(hits: list[dict], artist: str, title: str,
                   duration: float | None) -> str | None:
    def pairs(chosen):
        return [(f"https://lrclib.net/api/get/{hit['id']}",
                 hit.get("trackName", ""), [hit.get("artistName", "")])
                for hit in chosen]

    if duration:
        named = {url for url, name, people in pairs(hits)
                 if same_song(artist, title, name, people)}
        fitting = [hit for hit in hits if hit.get("syncedLyrics") and
                   f"https://lrclib.net/api/get/{hit['id']}" in named and
                   abs(float(hit.get("duration") or 0) - duration)
                   <= DURATION_S]
        if fitting:
            best = min(fitting, key=lambda h: (
                not h.get("hasWordSync"),
                abs(float(h.get("duration") or 0) - duration)))
            return f"https://lrclib.net/api/get/{best['id']}"
    # v1.0.47 (B738): a hit with times first (word times before line times)
    for wanted in (lambda h: h.get("hasWordSync"),
                   lambda h: h.get("syncedLyrics"), lambda h: True):
        found = best_named(pairs([h for h in hits if wanted(h)]), artist,
                           title)
        if found is not None:
            return found
    return None


def lrclib_raw(artist: str, title: str, fetch: Fetch,
               duration: float | None = None) -> str | None:
    """What LRCLIB knows of the best hit (its json), or ``None``. v1.0.111:
    the search answer already holds the texts and times, so the hit's own
    address is only asked when its word times are missing from it (halves
    the questions; LRCLIB answered 503 to many of the second ones)."""
    hits = lrclib_hits(artist, title, fetch)
    page = _lrclib_choose(hits, artist, title, duration)
    if page is None:
        return None
    hit = next(h for h in hits if page.endswith(f"/{h['id']}"))
    whole = (hit.get("syncedLyrics") or hit.get("plainLyrics")) and \
        (not hit.get("hasWordSync") or hit.get("lyricsfile"))
    return json.dumps(hit, ensure_ascii=False) if whole else \
        lrclib_fetch(fetch, page)


def search_page(search: str, link: str):
    """A finder for a site known by its search address and the mark of a
    song page (the owner's own sites, B715)."""

    def finder(artist: str, title: str, fetch: Fetch) -> str | None:
        quote = urllib.parse.quote_plus
        address = (search.replace("{artist}", quote(artist))
                   .replace("{title}", quote(title))
                   .replace("{query}", quote(f"{artist} {title}".strip())))
        html = fetch(address)
        candidates = []
        for href, text in re.findall(
                r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html,
                flags=re.S | re.I):
            url = urllib.parse.urljoin(address, href)
            wanted = link[3:] if link.startswith("re:") else None
            if wanted is not None:
                if not re.search(wanted, url):
                    continue
            elif link and link not in url:
                continue
            candidates.append((url, re.sub(r"<[^>]+>", " ", text)))
        return _best(candidates, artist, title)

    return finder


#: The finders of the program itself; the private parts add theirs
#: (v1.0.46, B735: :mod:`modules.plugins`).
FINDERS = {"lrclib": lrclib_page}


def finder_for(name: str):
    """The finder of a site: its own code, or its search address (B715)."""
    if name in FINDERS:
        return FINDERS[name]
    from . import lyrics_sites, plugins

    if name in plugins.registry().finders:
        return plugins.registry().finders[name]

    site = lyrics_sites.site_named(name)
    if site is None or not site.search:
        return None
    return search_page(site.search, site.link)


# ---------------------------------------------------------------------------
# Several sites, one text
# ---------------------------------------------------------------------------

def _similarity(a: list[str], b: list[str]) -> float:
    from rapidfuzz import fuzz

    return float(fuzz.token_sort_ratio(" ".join(normal_words(" ".join(a))),
                                       " ".join(normal_words(" ".join(b)))))


_WEIGHTS: dict = {}


def site_weights() -> dict[str, float]:
    """v1.0.254: ``{site: weight}`` of ``config\\site_weights.json`` (M.12),
    each against the mean (1.0 when not measured); read once per change."""
    try:
        from .case_rules import PROGRAM_CONFIG

        path = Path(PROGRAM_CONFIG) / "site_weights.json"
        stamp = path.stat().st_mtime
    except (OSError, ImportError):
        return {}
    if _WEIGHTS.get("_at") != stamp:
        try:
            sites = json.loads(path.read_text(encoding="utf-8"))["sites"]
            mean = sum(sites.values()) / len(sites)
            found = {str(k): float(v) / mean for k, v in sites.items()}
        except (OSError, ValueError, KeyError, TypeError,
                ZeroDivisionError):
            found = {}
        _WEIGHTS.clear()
        _WEIGHTS.update({"_at": stamp, "map": found})
    return _WEIGHTS["map"]


def consensus(texts: dict[str, list[str]], artist: str = "",
              title: str = "") -> Reference | None:
    """One text out of what the sites gave. The text that resembles the
    others most is the reference; a text that is not near it (another song
    under the same name) is left out. With one site that text is the
    reference."""
    texts = {k: v for k, v in texts.items()
             if sum(1 for line in v if line) >= MIN_LINES}
    if not texts:
        return None
    if len(texts) == 1:
        name, lines = next(iter(texts.items()))
        return Reference(artist, title, lines, [name], [], 100.0)
    names = list(texts)
    totals = {n: sum(_similarity(texts[n], texts[m]) for m in names if m != n)
              / (len(names) - 1) for n in names}
    # v1.0.254: the sites' weights (how far each was right against the
    # discs at 100 %) lean on the choice - the most trusted first
    weight = site_weights()
    centre = max(names, key=lambda n: (totals[n] * weight.get(n, 1.0),
                                       len(texts[n])))
    kept = [n for n in names
            if n == centre or _similarity(texts[n], texts[centre]) >= SAME_SONG]
    dropped = [n for n in names if n not in kept]
    agreement = (sum(_similarity(texts[n], texts[centre])
                     for n in kept if n != centre) / (len(kept) - 1)
                 if len(kept) > 1 else 100.0)
    return Reference(artist, title, texts[centre], kept, dropped, agreement)


# ---------------------------------------------------------------------------
# Fetching and keeping
# ---------------------------------------------------------------------------

def http_fetch(url: str) -> str:
    """One page, as a browser would ask for it."""
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT, "Accept-Language": "nl,en;q=0.8",
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
            data = answer.read()
            charset = answer.headers.get_content_charset() or "utf-8"
    except Exception as exc:                       # noqa: BLE001
        raise FetchError(t("err_fetch_failed").format(
            url=url, error=exc), getattr(exc, "code", None)) from exc
    return data.decode(charset, errors="replace")


#: v1.0.75: where a song is looked for by a piece of its text.
TEXT_SEARCH = "https://genius.com/api/search/multi?per_page=5&q="


def search_by_text(text: str, fetch: Fetch | None = None,
                   limit: int = 3) -> list[tuple[str, str]]:
    """v1.0.75: songs that hold ``text`` (a line or two read exactly from
    a disc): ``[(artist, title), ...]``, best first. For a disc whose
    lyrics turned out to be another song's. Empty when the search does
    not answer."""
    query = " ".join(str(text).split())[:120]
    if not query:
        return []
    paced = fetch is None
    if paced:
        # v1.0.328: Genius at the pace of this location
        with site_pace.Seat() as mine:
            wait = site_pace.turn("genius") if mine else None
        if wait is None:
            return []
        time.sleep(wait)
    try:
        data = json.loads((fetch or http_fetch)(
            TEXT_SEARCH + urllib.parse.quote(query)))
    except Exception as exc:  # noqa: BLE001 - no answer is no candidates
        if paced and not isinstance(exc, ValueError):
            site_pace.note("genius", False, *site_pace.refusal(exc))
        return []
    found: list[tuple[str, str]] = []
    sections = ((data or {}).get("response") or {}).get("sections") or []
    for section in sections:
        for hit in section.get("hits") or []:
            if hit.get("type") not in ("song", None):
                continue
            result = hit.get("result") or {}
            artist = ((result.get("primary_artist") or {}).get("name")
                      or result.get("artist_names") or "")
            title = result.get("title") or ""
            if artist and title and (artist, title) not in found:
                found.append((artist, title))
    return found[:limit]


#: v1.0.121 (8 November: lyrics not kept, the file name too long - a
#: title found by text was a whole verse):
#: a cache folder name is never longer than this; a longer one is cut and
#: gets a short hash, so it stays its own.
SLUG_MAX = 80


def _folder(artist: str, title: str, cache: Path) -> Path:
    name = slug(f"{artist} {title}") or "song"
    if len(name) > SLUG_MAX:
        import hashlib

        name = name[:SLUG_MAX - 9].rstrip("-") + "-" + \
            hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return cache / name


class Box:
    """v1.0.219: the kept files of one song (``reference.json``, a text
    per site, ``nothing.json`` ...) by their name: in the register on the
    program's computer (:mod:`modules.song_store`, table ``lyrics``), in
    the cache folder elsewhere (a helper) or when a folder of its own is
    given. Until M.6 swept the folders of before in, a song not in the
    register yet comes in from its folder once."""

    def __init__(self, folder: Path, in_register: bool) -> None:
        self.folder = Path(folder)
        self.key = self.folder.name
        self.db = in_register
        self._looked = False

    def _bring_in(self) -> None:
        from . import song_store

        if self._looked or not self.db:
            return
        self._looked = True
        if song_store.lyrics_sources(self.key) or not song_store.legacy():
            return
        try:
            files = [path for path in self.folder.iterdir()
                     if path.is_file()]
        except OSError:
            return
        for path in files:
            try:
                self.write(path.name, path.read_text(encoding="utf-8"),
                           at=path.stat().st_mtime)
            except (OSError, UnicodeDecodeError):
                continue

    def read(self, name: str) -> str | None:
        from . import song_store

        if self.db:
            self._bring_in()
            return song_store.lyrics_get(self.key, name)
        try:
            return (self.folder / name).read_text(encoding="utf-8")
        except OSError:
            return None

    def exists(self, name: str) -> bool:
        return self.read(name) is not None

    def names(self, suffix: str) -> list[str]:
        from . import song_store

        if self.db:
            self._bring_in()
            return [name for name in song_store.lyrics_sources(self.key)
                    if name.endswith(suffix)]
        try:
            return sorted(path.name for path in self.folder.glob(
                "*" + suffix))
        except OSError:
            return []

    def write(self, name: str, text: str, at=None) -> None:
        from . import song_store

        if self.db:
            song_key = ""
            if name == "reference.json":
                from . import library

                try:
                    data = json.loads(text)
                    song_key = library.key_of(data.get("artist", ""),
                                              data.get("title", ""))
                except (ValueError, AttributeError):
                    song_key = ""
            song_store.lyrics_put(self.key, name, text, song_key,
                                  chosen=name == "reference.json", at=at)
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8")

    def remove(self, name: str) -> None:
        from . import song_store

        if self.db:
            song_store.lyrics_remove(self.key, name)
            return
        (self.folder / name).unlink(missing_ok=True)


def box(artist: str, title: str, cache: Path | None = None) -> Box:
    """The kept files of a song (:class:`Box`)."""
    from . import song_store

    cache = Path(cache or CACHE_DIR)
    return Box(_folder(artist, title, cache),
               cache == Path(CACHE_DIR) and song_store.here())


#: v1.0.327: the sites whose hits were kept without a look at their name
#: (or at the artist's).
UNCHECKED = ("ytmusic", "qqmusic", "songteksten")


def doubtful(reference: Reference | None) -> bool:
    """v1.0.327: lyrics of one site alone, taken before its hits were held
    against the name of the song: to be asked again."""
    return reference is not None and not reference.checked and \
        len(reference.sources) == 1 and reference.sources[0] in UNCHECKED


def replace_doubtful(kept: Box, files: dict, drop: bool = False) -> bool:
    """The doubtful lyrics of a song put away for what the sites say now
    (``files`` of a lyrics round); ``drop``: also when that is nothing."""
    try:
        old = json.loads(kept.read("reference.json") or "")
        before = Reference("", "", [], list(old.get("sources") or []),
                           checked=bool(old.get("checked")))
        news = json.loads(str(files.get("reference.json") or
                              files.get("nothing.json") or ""))
    except (OSError, ValueError, AttributeError):
        return False
    # v1.0.327: more sites now than the one it had
    now = news.get("sources") or []
    more = len(now) >= 2 > len(before.sources) or (
        # v1.0.328: the same one, asked of more sites
        before.checked and len(before.sources) == 1 and
        set(before.sources) <= set(now))
    # a site that gave an error took nothing back
    gone = drop and set(before.sources) <= \
        set(news.get("asked") or []) - set(news.get("failed") or [])
    if not more and not (doubtful(before) and (now or gone)):
        return False
    for name in (["reference.json"] +
                 [f"{site}.{kind}" for site in before.sources
                  for kind in ("txt", "json")]):
        kept.remove(name)
    return True


def forget_references() -> None:
    """Every song's combined text forgotten (fetched again when asked)."""
    from . import song_store

    db = song_store.connect()
    if db is not None:
        with db:
            db.execute("DELETE FROM lyrics WHERE source='reference.json'")
    for old in Path(CACHE_DIR).glob("*/reference.json"):
        old.unlink()


#: The sites every reference fetched before v1.0.42 was asked.
_ASKED_BEFORE = ("songteksten", "genius", "azlyrics")
#: A song no site had is asked again after this many days.
NOTHING_DAYS = 7.0


#: v1.0.259 (the owner, 9 December: "Neil Diamond - Shilo [SC Karaoke]"
#: was found as "Neil Diamond - Shilo", kept under that name, and asked
#: again and again under its own): the name a song was found by, kept
#: under the name it was asked by.
ALIAS = "alias.json"


def cache_key(artist: str, title: str) -> str:
    """v1.0.259: the name of a song's kept files."""
    return _folder(artist, title, Path(".")).name


def _alias_of(kept: Box) -> tuple[str, str] | None:
    try:
        data = json.loads(kept.read(ALIAS) or "")
        return str(data["artist"]), str(data["title"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def is_cached(artist: str, title: str, cache: Path | None = None) -> bool:
    """v1.0.187: whether a song is kept, without reading it (v1.0.259: or
    found under another name)."""
    kept = box(artist, title, cache)
    return kept.exists("reference.json") or kept.exists(ALIAS)


def load_cached(artist: str, title: str, cache: Path | None = None,
                _follow: bool = True) -> Reference | None:
    kept = box(artist, title, cache)
    if _follow and not kept.exists("reference.json"):
        found_as = _alias_of(kept)
        if found_as is not None:
            return load_cached(*found_as, cache=cache, _follow=False)
    try:
        data = json.loads(kept.read("reference.json") or "")
        reference = Reference(data["artist"], data["title"],
                              list(data["lines"]),
                              list(data.get("sources", [])),
                              list(data.get("dropped", [])),
                              float(data.get("agreement", 100.0)))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    reference.asked = list(data.get("asked") or _ASKED_BEFORE)
    reference.checked = bool(data.get("checked"))
    reference.failed = dict(data.get("failed") or {})
    reference.versions = _site_texts(kept, reference.sources,
                                     reference.artist, reference.title)
    # B727: what was kept before the cleaning is cleaned when read
    reference.lines = clean_text(reference.lines, reference.artist,
                                 reference.title)
    return reference


def _site_texts(kept: Box, names, artist: str = "",
                title: str = "") -> dict[str, list[str]]:
    out = {}
    for name in names:
        text = kept.read(f"{name}.txt")
        if text is not None:
            out[name] = clean_text(text.splitlines(), artist, title)
    return out


def site_versions(reference: Reference,
                  cache: Path | None = None) -> dict[str, list[str]]:
    """v1.0.73: the text of every site that gave one for the song, also
    of the sites the comparison dropped - for a disc that turns out to
    hold another version than the one the sites agreed on."""
    kept = box(reference.artist, reference.title, cache)
    names = sorted(name[:-len(".txt")] for name in kept.names(".txt"))
    found = _site_texts(kept, names, reference.artist, reference.title)
    for name, lines in (reference.versions or {}).items():
        found.setdefault(name, lines)
    return {name: lines for name, lines in found.items() if lines}


def _nothing_asked(kept: Box) -> list[str] | None:
    """The sites asked lately for a song none of them had."""
    try:
        data = json.loads(kept.read("nothing.json") or "")
    except (OSError, ValueError):
        return None
    if time.time() - float(data.get("at", 0)) > NOTHING_DAYS * 86400:
        return None
    return list(data.get("asked") or [])


def nothing_lately(artist: str, title: str, cache: Path | None = None,
                   sources=None) -> bool:
    """v1.0.258 (the owner, 9 December: C.3 sent the same 23 songs to the
    helpers at every pass, nine times in a day): a song every site that is
    on was asked for lately without an answer - not asked again before
    :data:`NOTHING_DAYS`."""
    if sources is None:
        try:
            from . import lyrics_sites

            sources = lyrics_sites.active_sources() or SOURCES
        except Exception:  # noqa: BLE001 - the settings cannot be read
            sources = SOURCES
    for one, other in ((artist, title), (title, artist)):
        lately = _nothing_asked(box(one, other, cache))
        if lately is not None and set(sources) <= set(lately):
            return True
    return False


def search_variants(artist: str, title: str) -> list[tuple[str, str]]:
    """v1.0.95 (the owner: songs without lyrics found with other queries;
    a live version has much in common with the standard one): the other
    ways to ask for a song, the given one not among them - without what
    stands between brackets ("(Live)", "(Radio Version)", "(Medley)",
    "(Voz Sin Letra)"...), with the first artist only ("Ft", "&", "and",
    "vs", ","), "X, The" as "The X" and without "The"."""
    def bare(text: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"\s*[\(\[][^\)\]]*[\)\]]",
                                         "", str(text))).strip(" -")

    out: list[tuple[str, str]] = []

    def add(a: str, t_: str) -> None:
        pair = (a.strip(), t_.strip())
        if pair[0] and pair[1] and pair != (artist.strip(), title.strip()) \
                and pair not in out:
            out.append(pair)

    a0, t0 = bare(artist), bare(title)
    # v1.0.259 (the owner: there is more "pollution" than brackets; most
    # sites fill in the rest themselves): "feat. ..." without brackets,
    # what follows " - " or ":" in the title, a code in front
    t0 = re.sub(r"(?i)\s+(?:feat\.?|ft\.?|featuring)\s+.*$", "", t0) or t0
    a0 = re.sub(r"^[A-Z]{1,5}\d+[-\d]*\s+", "", a0) or a0
    titles = [t0]
    for mark in (" - ", ": "):
        if mark in t0:
            titles.append(t0.split(mark)[0].strip())
    the = re.match(r"^(.*),\s*the$", t0, re.IGNORECASE)
    if the:
        titles.append("The " + the.group(1))
    if " / " in t0:
        titles.append(t0.split(" / ")[0])
    # v1.0.237 (7 December: "Elton John - Emperor's New Clothes" is "The
    # Emperor's New Clothes"): with and without "The" in front, the
    # apostrophe typed one way and the other, "&" as "and"
    if re.match(r"(?i)^the\s", t0):
        titles.append(t0[4:])
    elif not the:
        titles.append("The " + t0)
    for title_ in list(titles):
        for old_, new_ in (("\u2019", "'"), ("'", "\u2019"), (" & ", " and ")):
            if old_ in title_:
                titles.append(title_.replace(old_, new_))
    first = re.split(r"\s+(?:ft\.?|feat\.?|featuring|&|and|vs\.?|x|with)\s+"
                     r"|\s*,\s*(?!the\b)", a0, flags=re.IGNORECASE)[0]
    artists = [a0, first]
    turned = re.match(r"^(.*),\s*the$", a0, re.IGNORECASE)
    if turned:
        artists.append("The " + turned.group(1))
    artists.append(re.sub(r"^the\s+|,\s*the$", "", a0,
                          flags=re.IGNORECASE))
    # v1.0.99 (K.1, 30 October: "Across The Universe (film) - Let It Be"
    # got the lyrics of the Beatles' "Across the Universe"): the singer in
    # brackets is the artist ("8 Mile (Eminem)"), and the bare name of a
    # film, musical or collection is no artist to ask by
    singer = performer(artist)
    if singer:
        artists.insert(0, singer)
    if is_work_name(artist):
        artists = [a_ for a_ in artists if a_ != a0 and a_ != first] or \
            ([singer] if singer else [])
    for a_ in artists:
        for t_ in titles:
            add(a_, t_)
    # v1.0.237 (the owner: artist and title turned round now and then):
    # the name turned round
    add(t0, a0)
    # v1.0.259 (the owner: "Neil Diamond Tennessee" should find the song
    # too): the title cut short to its first words, last
    words = t0.split()
    if len(words) >= 3:
        add(first, " ".join(words[:2]))
    elif len(words) == 2 and len(words[0]) >= 5:
        add(first, words[0])
    return out[:MAX_VARIANTS]


#: v1.0.259: at most this many other ways to ask (each asks every site).
MAX_VARIANTS = 14


#: v1.0.99: an "artist" that is a film, musical, show or collection.
_WORK = re.compile(r"(?i)\((?:\d{4}\s+)?(?:film|movie|musical|tv series|"
                   r"tv|soundtrack|series|show)\)|\bstandards\b|"
                   r"\bchristmas\b|\bdisney\b")
_NOT_A_SINGER = re.compile(r"(?i)^(?:\d{4}(?:\s+\w+)?|film|movie|musical|"
                           r"tv series|tv|live|remix|cover|soundtrack|"
                           r"series|show|version|edit|radio edit|"
                           r"acoustic|duet|karaoke)$")


def is_work_name(artist: str) -> bool:
    return bool(_WORK.search(str(artist)))


def performer(artist: str) -> str:
    """v1.0.99: the singer a name holds in brackets, "" when none:
    "8 Mile (Eminem)" -> "Eminem", "A Star is Born (2018 film) (Lady Gaga &
    Bradley Cooper)" -> "Lady Gaga & Bradley Cooper"."""
    for inner in reversed(re.findall(r"\(([^()]+)\)", str(artist))):
        inner = inner.strip()
        if inner and not _NOT_A_SINGER.match(inner) and \
                not re.search(r"(?i)\b(film|movie|musical)\b", inner):
            return inner
    return ""


#: v1.0.352: told of a site that is waited for longer than this (s).
WAITS: list = []
WAIT_SAID_S = 10.0


def fetch_reference(artist: str, title: str, **kwargs) -> Reference | None:
    """:func:`fetch_one`; v1.0.95: when no site had the song, the other
    ways to ask for it (:func:`search_variants`), the first that gives
    lyrics. v1.0.259: found that way, the name it was found by is kept
    under the name asked (:data:`ALIAS`), so it is not asked again."""
    began = time.monotonic()
    found = fetch_one(artist, title, **kwargs)
    if found is not None and getattr(found, "lines", None):
        return _more_sites(found, began, kwargs)
    for other_artist, other_title in search_variants(artist, title):
        # v1.0.267: 14 ways times every site took most of an hour for a
        # song no site has
        if time.monotonic() - began > SONG_BUDGET_S:
            break
        other = fetch_one(other_artist, other_title, **kwargs)
        if other is not None and getattr(other, "lines", None):
            try:
                kept = box(artist, title, kwargs.get("cache"))
                kept.write(ALIAS, json.dumps(
                    {"artist": getattr(other, "artist", other_artist),
                     "title": getattr(other, "title", other_title)},
                    ensure_ascii=False))
                kept.remove("nothing.json")
            except OSError:
                pass
            return other
    return found


#: v1.0.327: a song one site has is looked for on the others by this many
#: other ways of writing its name.
MORE_WAYS = 3


def _more_sites(found: Reference, began: float, kwargs: dict) -> Reference:
    """v1.0.327 (the owner, 25 December: "Laat aanvullen voor meerdere
    sites"): a song just fetched that one site has, asked of the other
    sites by the other ways to write its name; their texts kept beside it.
    One read from what was kept stays as it is."""
    if len(found.sources) != 1 or not found.fresh:
        return found
    asked = kwargs.get("sources") or tuple(found.asked)
    left = tuple(name for name in asked if name not in found.sources and
                 name not in found.dropped and name not in found.failed)
    texts = dict(found.versions)
    for artist, title in search_variants(found.artist,
                                         found.title)[:MORE_WAYS]:
        if not left or time.monotonic() - began > SONG_BUDGET_S:
            break
        other = fetch_one(artist, title, **{**kwargs, "sources": left})
        for name, lines in (getattr(other, "versions", None) or {}).items():
            texts.setdefault(name, lines)
        left = tuple(name for name in left if name not in texts)
    if len(texts) == len(found.versions):
        return found
    better = consensus(texts, found.artist, found.title)
    if better is None:
        return found
    better.asked, better.failed = found.asked, found.failed
    better.checked = True
    better.versions = {name: texts[name] for name in better.sources}
    try:
        kept = box(found.artist, found.title, kwargs.get("cache"))
        for name, lines in texts.items():
            kept.write(f"{name}.txt", "\n".join(lines))
        kept.write("reference.json", json.dumps(
            better.as_dict(), ensure_ascii=False, indent=1))
    except OSError:
        pass
    return better


class SiteTimeout(OSError):
    """A site that did not finish within :data:`SITE_DEADLINE_S`."""


def _in_time(work: Callable[[], object], seconds: float):
    """``work()`` in a thread of its own, waited for ``seconds``; a site
    that hangs (a read that never ends) is left behind, not waited for."""
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = work()
        except BaseException as exc:  # noqa: BLE001 - handed to the caller
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True, name="lyrics-site")
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise SiteTimeout(t("err_site_no_answer").format(
            seconds=int(seconds)))
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _host() -> str:
    return os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or \
        "here"


def site_health(cache: Path | None = None) -> dict:
    """``{computer: {site: {asked, found, empty, failed, timeouts,
    seconds, last_timeout}}}``."""
    try:
        data = json.loads((Path(cache or CACHE_DIR) / HEALTH_FILE)
                          .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def slow_sites(cache: Path | None = None, now: float | None = None) -> set:
    """The sites that ran out of time here within :data:`SLOW_SKIP_S`."""
    now = time.time() if now is None else now
    mine = site_health(cache).get(_host()) or {}
    return {name for name, row in mine.items() if isinstance(row, dict)
            and now - float(row.get("last_timeout") or 0) < SLOW_SKIP_S}


def health_place(cache: Path | None) -> Path:
    """Where the health is kept: beside the cache, or - for the passing
    folder of a lyrics round on a helper (``kt_lyrics_...``) - beside the
    computer's own cache, so a site that hung is skipped in its next
    rounds too."""
    cache = Path(cache or CACHE_DIR)
    return Path(CACHE_DIR) if cache.name.startswith("kt_lyrics_") else cache


def merge_health(found: dict, cache: Path | None = None) -> None:
    """The health a helper sent (``{computer: {site: row}}``) kept here
    beside the own, per computer (the newest wins)."""
    if not isinstance(found, dict) or not found:
        return
    place = Path(cache or CACHE_DIR)
    data = site_health(place)
    for host, rows in found.items():
        if isinstance(rows, dict) and host != _host():
            data[str(host)] = rows
    try:
        place.mkdir(parents=True, exist_ok=True)
        spare = place / f"{HEALTH_FILE}.{os.getpid()}.tmp"
        spare.write_text(json.dumps(data, indent=1), encoding="utf-8")
        spare.replace(place / HEALTH_FILE)
    except OSError:
        pass


def health_sheet(target: Path, cache: Path | None = None) -> int:
    """v1.0.271 (the owner: "of alle sites wel bereikbaar zijn"): per
    computer and site how it answered, in ``target`` (csv); how many
    rows."""
    import csv

    rows = []
    for host, sites in sorted(site_health(cache).items()):
        for name, row in sorted((sites or {}).items()):
            if not isinstance(row, dict):
                continue
            asked = int(row.get("asked") or 0)
            rows.append([host, name, asked, int(row.get("found") or 0),
                         int(row.get("empty") or 0),
                         int(row.get("failed") or 0),
                         int(row.get("timeouts") or 0),
                         round(float(row.get("seconds") or 0) / asked, 1)
                         if asked else ""])
    try:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8-sig", newline="") as sheet:
            writer = csv.writer(sheet, delimiter=";")
            writer.writerow(["computer", "site", "asked", "found", "empty",
                             "failed", "timeouts", "s_per_song"])
            writer.writerows(rows)
    except OSError:
        return 0
    return len(rows)


def _note_health(cache: Path, seen: dict) -> None:
    if not seen:
        return
    data = site_health(cache)
    mine = data.setdefault(_host(), {})
    for name, (outcome, seconds) in seen.items():
        row = mine.setdefault(name, {})
        row["asked"] = int(row.get("asked") or 0) + 1
        row[outcome] = int(row.get(outcome) or 0) + 1
        row["seconds"] = round(float(row.get("seconds") or 0) + seconds, 1)
        if outcome == "timeouts":
            row["last_timeout"] = time.time()
    try:
        path = Path(cache) / HEALTH_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(f"{HEALTH_FILE}.{os.getpid()}.tmp")
        spare.write_text(json.dumps(data, indent=1), encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass                            # a figure only


def fetch_one(artist: str, title: str, *, fetch: Fetch | None = None,
                    cache: Path | None = None, refresh: bool = False,
                    pause: Callable[[float], None] = time.sleep,
                    say: Callable[[str], None] | None = None,
                    sources: tuple[str, ...] | None = None
                    ) -> Reference | None:
    """The reference lyrics of a song, from the cache or from the sites.

    A site that does not answer, has no page for the song or gives a page
    that holds no lyrics is skipped; the answer is None when no site gave
    anything. What was fetched is kept in the cache folder, per site, next
    to the combined text.

    v1.0.42: a song whose artist and title were the other way round is
    the same song (B717); a site that was not asked yet (a new one in the
    list, B715) is asked and the comparison made again; a song no site had
    is not asked again for a week."""
    cache = cache or CACHE_DIR
    say = say or (lambda message: None)
    if sources is None:
        # v1.0.75: the owner's choice of sites (C.3 asked the program's
        # first three, also one he had switched off)
        try:
            from . import lyrics_sites

            sources = lyrics_sites.active_sources() or SOURCES
        except Exception:  # noqa: BLE001 - the settings cannot be read
            sources = SOURCES
    kept = box(artist, title, cache)
    swapped = box(title, artist, cache)
    if not kept.exists("reference.json") and \
            swapped.exists("reference.json"):
        kept, artist, title = swapped, title, artist
    found: dict[str, list[str]] = {}
    asked: list[str] = []
    failed: dict[str, float] = {}
    if not refresh:
        cached = load_cached(artist, title, cache)
        if cached is not None:
            waits = {name for name, at in cached.failed.items()
                     if time.time() - float(at) < NOTHING_DAYS * 86400}
            # v1.0.328: two sites that agree are enough
            if set(sources) <= set(cached.asked) | waits or (
                    len(cached.sources) >= 2 and set(sources) <=
                    set(cached.asked) | set(cached.failed)):
                return cached
            asked = list(cached.asked)
            failed = {name: cached.failed[name] for name in waits}
            found = _site_texts(kept, cached.sources + cached.dropped,
                                artist, title)
        else:
            lately = _nothing_asked(kept)
            if lately is not None and set(sources) <= set(lately):
                return None
    # v1.0.328: the real sites at the pace of this location
    paced = fetch is None
    if paced:
        # v1.0.353: by one at a time there; the others go on with what is
        # kept (C.15 asks what is missing later)
        with site_pace.Seat() as mine:
            return _ask(artist, title, kept, sources, found, asked, failed,
                        http_fetch, True, cache, pause, say) if mine else \
                load_cached(artist, title, cache)
    return _ask(artist, title, kept, sources, found, asked, failed, fetch,
                False, cache, pause, say)


def _beside(work: Callable[[str], None], names) -> None:
    """``work`` for every name at once; the first that falls over says so."""
    wrong: list[BaseException] = []

    def run(name: str) -> None:
        try:
            work(name)
        except BaseException as exc:  # noqa: BLE001 - said by the caller
            wrong.append(exc)

    lanes = [threading.Thread(target=run, args=(name,), daemon=True)
             for name in names]
    for lane in lanes:
        lane.start()
    for lane in lanes:
        lane.join()
    if wrong:
        raise wrong[0]


def _ask(artist: str, title: str, kept: Box, sources, found: dict,
         asked: list, failed: dict, fetch: Fetch, paced: bool, cache: Path,
         pause, say) -> Reference | None:
    """:func:`fetch_one`: the sites that were not asked yet."""
    extra: dict[str, str] = {}
    slow = slow_sites(health_place(cache))
    seen: dict[str, tuple[str, float]] = {}
    def one(name: str) -> None:
        if name in asked or name in failed:
            return
        finder = finder_for(name)
        if finder is None:
            # v1.0.46: a site of the private parts while they are away -
            # not asked, so it is asked when they are back
            return
        if name in slow:
            # v1.0.267: it hung here lately - not asked now, so later
            say(t("log_lyrics_site_slow").format(site=name))
            return
        if paced:
            wait = site_pace.turn(name)
            if wait is None:
                # at rest: asked when it is open again
                failed[name] = max(time.time(), site_pace.rest_until(
                    name)) - NOTHING_DAYS * 86400
                say(t("log_lyrics_site_rests").format(
                    site=name, how=site_pace.said(name)))
                return
            if wait >= WAIT_SAID_S:
                for tell in WAITS:
                    tell(name, wait)
            pause(wait)
        asked.append(name)

        def step(name=name, finder=finder):
            if name == "lrclib":
                raw = lrclib_raw(artist, title, fetch)
                return raw, raw
            page = finder(artist, title, fetch)
            if isinstance(page, Text):
                return page, str(page)
            if page is not None:
                pause(PAUSE_S)
                return page, fetch(page)
            return None, ""

        began = time.monotonic()
        try:
            page, raw = _in_time(step, SITE_DEADLINE_S)
            if page is None:
                if paced:
                    site_pace.note(name, True)
                seen[name] = ("empty", time.monotonic() - began)
                say(t("log_lyrics_no_page").format(site=name))
                return
            lines = clean_text(parse_lyrics(name, raw), artist, title)
            if sum(1 for line in lines if line) < MIN_LINES:
                lines = []
        except SiteTimeout as exc:
            asked.remove(name)
            slow.add(name)
            seen[name] = ("timeouts", time.monotonic() - began)
            failed[name] = time.time()
            if paced:
                site_pace.note(name, False)
            say(t("log_lyrics_site_failed").format(site=name, error=exc))
            return
        except (FetchError, OSError, ValueError) as exc:
            seen[name] = ("failed", time.monotonic() - began)
            # v1.0.327 (the owner: more sites; 51,156 songs had one): an
            # error is no answer - asked again later
            asked.remove(name)
            failed[name] = time.time()
            if paced:
                status, after = site_pace.refusal(exc)
                if site_pace.note(name, False, status, after):
                    logger.info(t("log_lyrics_site_rests").format(
                        site=name, how=site_pace.said(name)))
            say(t("log_lyrics_site_failed").format(site=name, error=exc))
            return
        seen[name] = ("found" if lines else "empty",
                      time.monotonic() - began)
        if paced:
            site_pace.note(name, True)
        pause(PAUSE_S)
        if lines:
            found[name] = lines
            if name == "lrclib":
                extra[name] = raw
            say(t("log_lyrics_found").format(
                site=name, lines=sum(1 for line in lines if line)))
        else:
            say(t("log_lyrics_empty").format(site=name))

    # v1.0.355: every site for itself, all at once - one after the other the
    # one that looks for a location took 36 seconds a song
    if paced:
        _beside(one, sources)
        found = {name: found[name] for name in [
            *(name for name in found if name not in sources),
            *(name for name in sources if name in found)]}
        asked.sort(key=lambda name: list(sources).index(name)
                   if name in sources else -1)
    else:
        for name in sources:
            one(name)
    _note_health(health_place(cache), seen)
    reference = consensus(found, artist, title)
    try:
        if reference is None:
            kept.write("nothing.json", json.dumps(
                {"asked": asked + list(failed), "failed": list(failed),
                 "at": time.time()}))
            return None
        reference.asked = asked
        reference.failed = failed
        reference.checked = True
        reference.versions = {name: found[name] for name in reference.sources}
        for name, lines in found.items():
            kept.write(f"{name}.txt", "\n".join(lines))
        for name, raw in extra.items():
            # LRCLIB's lines with their times, for what comes later
            kept.write(f"{name}.json", raw)
        kept.write("reference.json", json.dumps(
            reference.as_dict(), ensure_ascii=False, indent=1))
        kept.remove("nothing.json")
    except OSError as exc:
        logger.warning(t("log_lyrics_cache_failed"), exc)
    reference.fresh = True
    return reference


# ---------------------------------------------------------------------------
# Choosing between versions by what was seen or heard (B716)
# ---------------------------------------------------------------------------

#: What a line of a version that is nowhere in the evidence costs.
EXTRA_PRICE = 0.25
#: The evidence takes another version than the sites chose only when it
#: fits this much better.
CHOICE_MARGIN = 0.03


def evidence_score(version: list[str], evidence: list[str]) -> float:
    """How well a version of the text fits the words that were read in the
    video or heard by Whisper: the share of those words it holds in their
    order, less a price for its words that were nowhere seen or heard.
    Whole texts are compared, so a few misread words do not decide; a verse
    that is missing does."""
    import difflib

    words = normal_words(" ".join(version))
    if not words or not evidence:
        return 0.0
    matcher = difflib.SequenceMatcher(None, words, evidence, autojunk=False)
    same = sum(block.size for block in matcher.get_matching_blocks())
    return same / len(evidence) - EXTRA_PRICE * (len(words) - same) / \
        len(words)


#: v1.0.327: two sites give the same text, but for a few words, from this
#: likeness (0-100).
AGREED = 80.0


def leading(reference: Reference | None, evidence: list[str],
            by: str = "") -> Reference | None:
    """v1.0.327: the text two or more sites agree on, or None. Where their
    texts differ, the site that has the words read or heard (``evidence``)
    right most often leads the song; alike, the first."""
    if reference is None:
        return None
    versions = {name: lines for name, lines in reference.versions.items()
                if sum(1 for line in lines if line) >= MIN_LINES}
    groups = [[name] + [other for other in versions if other != name and
                        _similarity(versions[name], versions[other]) >=
                        AGREED] for name in versions]
    group = max(groups, key=len, default=[])
    if len(group) < 2:
        return None
    evidence = [word for word in evidence if word]
    scores = {name: round(evidence_score(versions[name], evidence), 4)
              for name in versions if name in group}
    best = max(scores, key=lambda name: scores[name])
    from dataclasses import replace

    return replace(reference, lines=versions[best],
                   sources=[best] + [n for n in scores if n != best],
                   chosen_by=by, scores=scores,
                   sites_choice=(reference.sources or [""])[0])


def alias_name(key: str) -> tuple[str, str] | None:
    """The name the song of ``key`` was found by, if by another."""
    return _alias_of(Box(Path(CACHE_DIR) / key, song_store_here()))


def song_store_here() -> bool:
    from . import song_store

    return song_store.here()


def choose_version(reference: Reference | None, evidence: list[str],
                   by: str) -> Reference | None:
    """The version of the text that fits what was seen or heard best,
    when the sites gave versions of the song that differ; the reference
    as it was when there is one version or no evidence. ``by`` says what
    the evidence is ("ocr", "whisper")."""
    if reference is None:
        return None
    versions = {name: lines for name, lines in reference.versions.items()
                if sum(1 for line in lines if line) >= MIN_LINES}
    evidence = [w for w in evidence if w]
    if len(versions) < 2 or len(evidence) < 10:
        return reference
    # v1.0.327: two sites that agree lead
    agreed = leading(reference, evidence, by)
    if agreed is not None:
        return agreed
    scores = {name: round(evidence_score(lines, evidence), 4)
              for name, lines in versions.items()}
    first = (reference.sources or [""])[0]
    best = max(scores, key=lambda name: (scores[name], name == first))
    if first in scores and scores[best] - scores[first] < CHOICE_MARGIN:
        best = first            # v1.0.44: a tie stays what the sites chose
    chosen = Reference(reference.artist, reference.title, versions[best],
                       [best] + [n for n in reference.sources if n != best],
                       reference.dropped, reference.agreement,
                       reference.versions, reference.asked, by, scores,
                       (reference.sources or [""])[0])
    return chosen


# ---------------------------------------------------------------------------
# v1.0.107 (I4, after python-lyrics-transcriber): the sites vote per word
# ---------------------------------------------------------------------------

#: A line of another site counts for a line of the text when they agree
#: this much (0-1).
VOTE_LINE = 0.6


def voted(reference: "Reference | None") -> "Reference | None":
    """The text with every word the other sites agree on otherwise put
    right: per line of the text, the most alike line of every other site
    (at least :data:`VOTE_LINE`); where they put another word in the same
    place, the word most sites have wins - the text's own site counts as
    one, so it takes two sites against one. Lines and their number stay;
    only a word that more sites have replaces one. ``voted_words`` in
    ``scores`` says how many."""
    from difflib import SequenceMatcher

    if reference is None:
        return None
    first = (getattr(reference, "sources", None) or [""])[0]
    others = [lines for name, lines in
              (getattr(reference, "versions", None) or {}).items()
              if name != first and lines]
    if len(others) < 2:
        return reference
    out_lines, changed = [], 0
    for line in reference.lines:
        words = str(line).split()
        plains = [w.lower().strip(".,!?;:\"'()") for w in words]
        votes: list[dict[str, int]] = [{p: 1} for p in plains]
        spelled: list[dict[str, str]] = [{p: w} for p, w in zip(plains, words)]
        for lines in others:
            best, score = None, VOTE_LINE
            for candidate in lines:
                other = str(candidate).split()
                found = SequenceMatcher(None, plains, [
                    w.lower().strip(".,!?;:\"'()") for w in other],
                    autojunk=False).ratio()
                if found >= score:
                    best, score = other, found
            if best is None:
                continue
            other_plain = [w.lower().strip(".,!?;:\"'()") for w in best]
            matcher = SequenceMatcher(None, plains, other_plain,
                                      autojunk=False)
            for tag, i1, i2, j1, j2 in matcher.get_opcodes():
                if tag == "equal":
                    for k in range(i2 - i1):
                        votes[i1 + k][plains[i1 + k]] += 1
                elif tag == "replace" and i2 - i1 == j2 - j1:
                    for k in range(i2 - i1):
                        word = other_plain[j1 + k]
                        votes[i1 + k][word] = votes[i1 + k].get(word, 0) + 1
                        spelled[i1 + k].setdefault(word, best[j1 + k])
        new = []
        for k, word in enumerate(words):
            tally = votes[k]
            top = max(tally, key=lambda w: (tally[w], w == plains[k]))
            if top != plains[k] and tally[top] > tally[plains[k]]:
                new.append(spelled[k][top])
                changed += 1
            else:
                new.append(word)
        out_lines.append(" ".join(new) if words else line)
    if not changed:
        return reference
    from dataclasses import replace

    return replace(reference, lines=out_lines,
                   scores=dict(reference.scores or {}, voted_words=changed))
