"""Direct links to karaoke videos on YouTube (v1.0.46, B736; a public part since v1.0.255).

With the owner's own key for the YouTube Data API (in
``config/youtube.json``, filled in by hand or in the settings) a song is
searched once; the video that fits best is kept in
``cache/youtube_links.json`` and given as a direct link from then on. A
search costs 100 of the 10,000 units a day the key has; the program keeps
to ``daily_searches`` and, when YouTube says the day is used up, stops
until the next day (YouTube's day starts at midnight Pacific time).
Without a key, out of searches or when nothing fits: the search link.

Which video fits: its title holds every word of the song's title and the
word "karaoke"; a channel in ``avoided_channels`` is never taken (Zoom
Karaoke records the music anew), one in ``preferred_channels`` goes first;
the artist's name in the title counts, and so do "original" and
"instrumental". "In the style of" is a cover - never taken.
"""
from __future__ import annotations

import html
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from modules.song_links import SEARCH_SUFFIX, SongLink, search_link
from modules.translations import t

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = _ROOT / "config" / "youtube.json"
CACHE_FILE = _ROOT / "cache" / "youtube_links.json"
API_URL = "https://www.googleapis.com/youtube/v3/search"
WATCH_URL = "https://www.youtube.com/watch?v={id}"
TIMEOUT_S = 15.0
#: Units a day and what one search costs (YouTube Data API v3).
UNITS_A_DAY = 10_000
SEARCH_UNITS = 100
DEFAULT_DAILY = 90
#: A song with no fitting video is searched again after this many days.
RETRY_DAYS = 30
#: Words of a cover, never the song (English: the titles on YouTube are).
COVER_MARKS = ("in the style of",)
BONUS_MARKS = ("original", "instrumental")

DEFAULTS = {
    "api_key": "",
    "search_suffix": SEARCH_SUFFIX,
    "preferred_channels": ["Sing King"],
    "avoided_channels": ["Zoom Karaoke"],
    "daily_searches": DEFAULT_DAILY,
}
#: The short guide in the file (English, like the pages it points to).
HELP = [
    "YouTube Data API v3 key for direct links to karaoke videos "
    "(home use).",
    "1. Go to https://console.cloud.google.com/ and create a project "
    "(free, no payment needed).",
    "2. APIs & Services > Library > 'YouTube Data API v3' > Enable.",
    "3. APIs & Services > Credentials > Create credentials > API key.",
    "4. Restrict the key: API restrictions > only 'YouTube Data API v3'.",
    "5. Paste the key below as api_key. Empty key: the tool gives search "
    "links only.",
    "Quota: 10,000 units a day; one search costs 100 units, so about 100 "
    "songs a day.",
    "Found links are kept, so every song is searched once. Out of quota: "
    "search links until the next day.",
    "avoided_channels: never linked (Zoom Karaoke mostly has re-recorded "
    "music, not the original).",
    "Other keys in this file belong to other parts and are kept as they "
    "are.",
    "Keep this file private: it is never exported or published.",
]


# -- the settings -------------------------------------------------------------------------

def load_settings(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    out = dict(DEFAULTS)
    if isinstance(data, dict):
        out.update({k: data[k] for k in DEFAULTS if k in data})
        # v1.0.255: keys of other parts are kept as they are
        out.update({k: v for k, v in data.items() if k not in DEFAULTS})
    out["api_key"] = str(out.get("api_key") or "").strip()
    for name in ("preferred_channels", "avoided_channels"):
        value = out.get(name) or []
        if isinstance(value, str):
            value = [part for part in value.split(",")]
        out[name] = [str(part).strip() for part in value if str(part).strip()]
    try:
        out["daily_searches"] = max(0, min(UNITS_A_DAY // SEARCH_UNITS,
                                           int(out["daily_searches"])))
    except (TypeError, ValueError):
        out["daily_searches"] = DEFAULT_DAILY
    return out


def save_settings(settings: dict, path: Path | None = None) -> None:
    target = path or CONFIG_FILE
    data = {"_help": HELP}
    data.update({k: settings.get(k, DEFAULTS[k]) for k in DEFAULTS})
    # v1.0.255: keys of other parts go along unchanged
    data.update({k: v for k, v in settings.items()
                 if k not in DEFAULTS and k != "_help"})
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_suffix(".json.tmp")
        spare.write_text(json.dumps(data, ensure_ascii=False, indent=1)
                         + "\n", encoding="utf-8")
        spare.replace(target)
    except OSError as exc:
        logger.warning(t("log_youtube_settings_not_saved"), exc)


def ensure_settings_file(path: Path | None = None) -> None:
    """The file with its guide, for the owner to fill in by hand."""
    target = path or CONFIG_FILE
    if not target.exists():
        save_settings(dict(DEFAULTS), target)


# -- what was found -------------------------------------------------------------------------

def today(now: float | None = None) -> str:
    """YouTube's day: it starts at midnight Pacific time (UTC-8 is near
    enough for counting)."""
    return time.strftime("%Y-%m-%d", time.gmtime(
        (time.time() if now is None else now) - 8 * 3600))


def _load_cache(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or CACHE_FILE).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("links", {})
            data.setdefault("none", {})
            return data
    except (OSError, ValueError):
        pass
    return {"day": "", "used": 0, "exhausted": "", "links": {}, "none": {}}


def _save_cache(data: dict, path: Path | None = None) -> None:
    target = path or CACHE_FILE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_suffix(".json.tmp")
        spare.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        spare.replace(target)
    except OSError as exc:
        logger.warning(t("log_youtube_cache_not_saved"), exc)


def song_key(artist: str, title: str) -> str:
    from modules.lyrics_fetch import normal_words

    return " ".join(normal_words(artist)) + "|" + " ".join(
        normal_words(title))


def searches_left(settings: dict, cache: dict, now: float | None = None
                  ) -> int:
    day = today(now)
    if cache.get("exhausted") == day:
        return 0
    used = int(cache.get("used") or 0) if cache.get("day") == day else 0
    return max(0, int(settings["daily_searches"]) - used)


def status(now: float | None = None) -> dict:
    """For the settings: searches today, what is left, links kept."""
    settings, cache = load_settings(), _load_cache()
    day = today(now)
    return {"used": int(cache.get("used") or 0)
            if cache.get("day") == day else 0,
            "left": searches_left(settings, cache, now),
            "kept": len(cache.get("links") or {}),
            "key": bool(settings["api_key"])}


# -- searching ----------------------------------------------------------------------------------

class QuotaUsedUp(Exception):
    """YouTube says the key's searches for the day are used up."""


def _http_get(url: str) -> str:
    request = urllib.request.Request(url, headers={"Accept":
                                                   "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
            return answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        if exc.code == 403 and ("quotaExceeded" in body or
                                "dailyLimitExceeded" in body):
            raise QuotaUsedUp(body[:200]) from exc
        # v1.0.175: why, for the log (the address holds the key: never
        # logged)
        found = re.search(r'"reason":\s*"(\w+)"', body)
        exc.why = found.group(1) if found else ""
        raise


#: Replaced by the tests.
_get = _http_get


def search(artist: str, title: str, settings: dict) -> list[dict]:
    """The videos YouTube gives for the song: ``{"id", "title",
    "channel"}``."""
    query = " ".join(part for part in (artist, title,
                                       settings["search_suffix"])
                     if part and part.strip())
    url = API_URL + "?" + urllib.parse.urlencode({
        "part": "snippet", "type": "video", "maxResults": 15,
        "q": query, "key": settings["api_key"]})
    data = json.loads(_get(url))
    out = []
    for item in data.get("items") or []:
        video = (item.get("id") or {}).get("videoId")
        snippet = item.get("snippet") or {}
        if video:
            out.append({"id": video,
                        "title": html.unescape(str(snippet.get("title", ""))),
                        "channel": html.unescape(str(snippet.get(
                            "channelTitle", "")))})
    return out


def _has(name: str, channels: list[str]) -> bool:
    name = name.lower()
    return any(channel.lower() in name for channel in channels if channel)


def choose(videos: list[dict], artist: str, title: str,
           settings: dict) -> dict | None:
    """The video that fits the song best, or ``None``."""
    from modules.lyrics_fetch import normal_words

    wanted = set(normal_words(title))
    people = set(normal_words(artist))
    best, best_score = None, 0.0
    for video in videos:
        name = video["title"].lower()
        words = set(normal_words(video["title"]))
        if not wanted or not wanted <= words or "karaoke" not in name:
            continue
        if any(mark in name for mark in COVER_MARKS):
            continue
        if _has(video["channel"], settings["avoided_channels"]):
            continue
        score = 1.0
        if people:
            score += len(people & words) / len(people)
        if _has(video["channel"], settings["preferred_channels"]):
            score += 2.0
        score += 0.5 * sum(1 for mark in BONUS_MARKS if mark in name)
        if score > best_score:
            best, best_score = video, score
    return best


def find(artist: str, title: str, look_up: bool,
         settings: dict | None = None, now: float | None = None,
         cache_path: Path | None = None) -> dict | None:
    """The video kept for the song, or (``look_up``) found now."""
    settings = settings or load_settings()
    cache = _load_cache(cache_path)
    key = song_key(artist, title)
    if key in cache["links"]:
        return cache["links"][key]
    if not look_up or not settings["api_key"]:
        return None
    moment = time.time() if now is None else now
    if moment - float(cache["none"].get(key, 0)) < RETRY_DAYS * 86400:
        return None
    if searches_left(settings, cache, now) <= 0:
        logger.info(t("log_youtube_no_searches_left"))
        return None
    day = today(now)
    if cache.get("day") != day:
        cache["day"], cache["used"] = day, 0
    cache["used"] = int(cache.get("used") or 0) + 1
    try:
        videos = search(artist, title, settings)
    except QuotaUsedUp:
        cache["exhausted"] = day
        _save_cache(cache, cache_path)
        logger.warning(t("log_youtube_quota_used_up"))
        return None
    except (OSError, ValueError) as exc:
        _save_cache(cache, cache_path)
        logger.warning(t("log_youtube_search_failed"), title, exc)
        return None
    chosen = choose(videos, artist, title, settings)
    if chosen is None:
        cache["none"][key] = moment
    else:
        cache["links"][key] = dict(chosen, at=moment)
    _save_cache(cache, cache_path)
    return chosen


def provider(artist: str, title: str, look_up: bool) -> list[SongLink]:
    settings = load_settings()
    out = []
    video = find(artist, title, look_up, settings)
    if video is not None:
        out.append(SongLink("direct", WATCH_URL.format(id=video["id"]),
                            f"{video['title']} ({video['channel']})"))
    out.append(search_link(artist, title, settings["search_suffix"]))
    return out


# -- the settings tab ----------------------------------------------------------------------------

def build_group(parent=None, context=None):
    """The group "YouTube" in the settings: the key and the rest of
    ``config/youtube.json``."""
    from PySide6.QtWidgets import (QCheckBox, QFormLayout, QGroupBox,
                                   QHBoxLayout, QLabel, QLineEdit,
                                   QPushButton, QSpinBox, QVBoxLayout)

    from PySide6.QtCore import Qt

    ensure_settings_file()
    settings = load_settings()
    group = QGroupBox(t("youtube_group"), parent)
    layout = QVBoxLayout(group)
    guide = QLabel(t("youtube_guide"))
    guide.setWordWrap(True)
    guide.setOpenExternalLinks(True)
    guide.setTextFormat(Qt.RichText)
    layout.addWidget(guide)
    form = QFormLayout()
    key_row = QHBoxLayout()
    key = QLineEdit(settings["api_key"])
    key.setEchoMode(QLineEdit.Password)
    key.setPlaceholderText(t("youtube_key_placeholder"))
    key_row.addWidget(key, 1)
    show = QCheckBox(t("youtube_key_show"))
    show.toggled.connect(lambda on: key.setEchoMode(
        QLineEdit.Normal if on else QLineEdit.Password))
    key_row.addWidget(show)
    form.addRow(t("youtube_key"), key_row)
    daily = QSpinBox()
    daily.setRange(0, UNITS_A_DAY // SEARCH_UNITS)
    daily.setValue(int(settings["daily_searches"]))
    form.addRow(t("youtube_daily"), daily)
    preferred = QLineEdit(", ".join(settings["preferred_channels"]))
    form.addRow(t("youtube_preferred"), preferred)
    avoided = QLineEdit(", ".join(settings["avoided_channels"]))
    form.addRow(t("youtube_avoided"), avoided)
    suffix = QLineEdit(settings["search_suffix"])
    form.addRow(t("youtube_suffix"), suffix)
    layout.addLayout(form)
    row = QHBoxLayout()
    state = QLabel()
    state.setStyleSheet("color: #666;")

    def show_state() -> None:
        now = status()
        state.setText(t("youtube_status").format(
            used=now["used"], left=now["left"], kept=now["kept"]) if
            now["key"] else t("youtube_status_no_key"))

    def keep() -> None:
        save_settings({
            "api_key": key.text().strip(),
            "daily_searches": daily.value(),
            "preferred_channels": [p.strip() for p in
                                   preferred.text().split(",") if p.strip()],
            "avoided_channels": [p.strip() for p in avoided.text().split(",")
                                 if p.strip()],
            "search_suffix": suffix.text().strip() or SEARCH_SUFFIX,
            # v1.0.255: what other parts keep in the file stays
            **{k: v for k, v in load_settings().items()
               if k not in DEFAULTS}})
        show_state()

    button = QPushButton(t("youtube_keep"))
    button.clicked.connect(keep)
    row.addWidget(state, 1)
    row.addWidget(button)
    layout.addLayout(row)
    show_state()
    return group


def register(registry) -> None:
    registry.links.append(provider)
    registry.settings.append(build_group)


#: The texts of this part (v1.0.46: the parts bring their own,
#: :mod:`modules.plugins` adds them to the table).
TRANSLATIONS = {
    "nl": {
        "youtube_group": "YouTube",
        "youtube_guide": "<b>How to get a YouTube Data API key</b> (free, about 100 songs a day):<br>1. Go to <a href='https://console.cloud.google.com/'>console.cloud.google.com</a> and create a project (no payment needed).<br>2. APIs &amp; Services &gt; Library &gt; <i>YouTube Data API v3</i> &gt; Enable.<br>3. APIs &amp; Services &gt; Credentials &gt; Create credentials &gt; API key.<br>4. Restrict the key: API restrictions &gt; only <i>YouTube Data API v3</i>.<br>5. Paste the key below and press Keep. Without a key (or when the day's searches are used up) the program gives search links.",
        "youtube_key": "API-sleutel",
        "youtube_key_placeholder": "plak hier je YouTube Data API v3-sleutel",
        "youtube_key_show": "tonen",
        "youtube_daily": "Zoekopdrachten per dag",
        "youtube_preferred": "Voorkeurskanalen",
        "youtube_avoided": "Nooit deze kanalen",
        "youtube_suffix": "Achter de zoekterm",
        "youtube_status": "Vandaag {used} gezocht, nog {left} over; {kept} links bewaard.",
        "youtube_status_no_key": "Geen sleutel: alleen zoeklinks.",
        "youtube_keep": "Bewaren",
        "log_youtube_settings_not_saved": "YouTube-instellingen niet bewaard: %s",
        "log_youtube_cache_not_saved": "Gevonden YouTube-links niet bewaard: %s",
        "log_youtube_no_searches_left": "De zoekopdrachten op YouTube voor vandaag zijn op; zoeklink in plaats van directe link",
        "log_youtube_quota_used_up": "YouTube meldt dat het dagtegoed van de sleutel op is; tot morgen alleen zoeklinks",
        "log_youtube_search_failed": "Zoeken op YouTube naar %s mislukt: %s",
    },
    "en": {
        "youtube_group": "YouTube",
        "youtube_guide": "<b>How to get a YouTube Data API key</b> (free, about 100 songs a day):<br>1. Go to <a href='https://console.cloud.google.com/'>console.cloud.google.com</a> and create a project (no payment needed).<br>2. APIs &amp; Services &gt; Library &gt; <i>YouTube Data API v3</i> &gt; Enable.<br>3. APIs &amp; Services &gt; Credentials &gt; Create credentials &gt; API key.<br>4. Restrict the key: API restrictions &gt; only <i>YouTube Data API v3</i>.<br>5. Paste the key below and press Keep. Without a key (or when the day's searches are used up) the program gives search links.",
        "youtube_key": "API key",
        "youtube_key_placeholder": "paste your YouTube Data API v3 key here",
        "youtube_key_show": "show",
        "youtube_daily": "Searches a day",
        "youtube_preferred": "Preferred channels",
        "youtube_avoided": "Never these channels",
        "youtube_suffix": "After the search words",
        "youtube_status": "Today {used} searched, {left} left; {kept} links kept.",
        "youtube_status_no_key": "No key: search links only.",
        "youtube_keep": "Keep",
        "log_youtube_settings_not_saved": "YouTube settings not kept: %s",
        "log_youtube_cache_not_saved": "Found YouTube links not kept: %s",
        "log_youtube_no_searches_left": "The YouTube searches for today are used up; a search link instead of a direct one",
        "log_youtube_quota_used_up": "YouTube says the key's quota for the day is used up; search links only until tomorrow",
        "log_youtube_search_failed": "Searching YouTube for %s failed: %s",
    },
}
