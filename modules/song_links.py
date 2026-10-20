"""Links to a karaoke video of a song (v1.0.46, B736).

To find a karaoke video for a song project (to put in the videos folder),
the program gives a link: a search on YouTube for the song, which needs
nothing and fetches nothing - the owner clicks and looks in his browser.
The private parts (:mod:`modules.plugins`) may give a direct link to the
video that fits best, found with the owner's own key; when they are not
there, the key is missing or its searches for the day are used up, the
search link is what there is.
"""
from __future__ import annotations

import logging
import urllib.parse
from dataclasses import dataclass

from .translations import t

logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.youtube.com/results?search_query={query}"
#: What is searched for after the artist and the title.
SEARCH_SUFFIX = "karaoke"


@dataclass(frozen=True)
class SongLink:
    #: "direct" (one video) or "search" (a search page).
    kind: str
    url: str
    #: What the link shows (the video's title and channel, or the search).
    label: str


def search_link(artist: str, title: str,
                suffix: str = SEARCH_SUFFIX) -> SongLink:
    words = " ".join(part for part in (artist, title, suffix)
                     if part and part.strip())
    return SongLink("search", SEARCH_URL.format(
        query=urllib.parse.quote_plus(words)),
        t("song_links_search").format(query=words))


def links(artist: str, title: str, look_up: bool = False) -> list[SongLink]:
    """The links to a song: direct ones first, then a search. With
    ``look_up`` a private part may ask its service (and spend from the
    day's searches); without, only what it found before is given."""
    from . import plugins

    out: list[SongLink] = []
    for provider in plugins.registry().links:
        try:
            out += list(provider(artist, title, look_up))
        except Exception:  # noqa: BLE001 - a link, never the program
            logger.exception(t("log_song_links_failed"), title)
    if not any(link.kind == "search" for link in out):
        out.append(search_link(artist, title))
    seen: set[str] = set()
    unique = []
    for link in sorted(out, key=lambda link: link.kind != "direct"):
        if link.url not in seen:
            seen.add(link.url)
            unique.append(link)
    return unique


def best(artist: str, title: str, look_up: bool = False) -> SongLink:
    return links(artist, title, look_up)[0]


def markdown(link: SongLink) -> str:
    label = link.label.replace("[", "(").replace("]", ")").replace("|", "/")
    return f"[{label}]({link.url})"
