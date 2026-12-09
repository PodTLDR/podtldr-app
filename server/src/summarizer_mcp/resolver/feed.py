"""Podcast RSS feeds: one episode, named by its feed and its guid, or by its audio file.

Two link shapes are matched, both without the network:

* an **episode link**, ``<feed URL>#guid=<percent-encoded guid>``. The library
  page's episode picker (``list_feed_episodes``) hands these out, and a person
  can write one by hand. The platform id is the same link with the feed URL
  normalised (lower-case scheme and host, no default port, no fragment except
  the guid).
* an **audio file link** (the feed's enclosure): any http(s) link whose path
  ends in a common audio extension. Its platform id is the link, normalised the
  same way. An audio link and a feed pick of the same episode are two items:
  the feed's enclosure is never stored as an alias. Items are shared by every
  user, and anyone can publish a feed whose enclosure names someone else's
  audio file, so the feed's word cannot be trusted to name that file.

A feed URL alone is not an item; ``list_episodes`` reads it for the picker.

``resolve`` reads the feed through ``netguard.safe_fetch`` (public hosts only,
redirects checked, size and time capped) and fills title, show, duration,
language, publish date, category, the cover image and the feed URL as the
creator's id. It never downloads audio: for an audio link it only asks for the
headers.

The cover is the episode's ``<itunes:image href>``, else the show's: the
channel's ``<itunes:image href>``, then its ``<image><url>``: the first of these
that ``models.thumbnail_url`` accepts (https only), so an ``http:`` image is
skipped for the next one, never upgraded. It is passed on as the feed gives it.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC
from email.utils import parsedate_to_datetime
from typing import cast
from urllib.parse import SplitResult, quote, unquote, urlsplit, urlunsplit

import httpx

from ..models import thumbnail_url
from .base import ItemMetadata, ItemNotFound, LinkMatch, ResolveError
from .netguard import BlockedURL, FetchFailed, Resolver, safe_fetch, system_resolve
from .youtube import clean_text

PLATFORM = "podcast"
MAX_FEED_BYTES = 16 * 1024 * 1024
MAX_ID = 512  # items.platform_id
MAX_GUID = 300
AUDIO_EXTENSIONS = (
    ".mp3",
    ".m4a",
    ".m4b",
    ".aac",
    ".ogg",
    ".oga",
    ".opus",
    ".wav",
    ".flac",
    ".mp4",
)
FEED_ACCEPT = "application/rss+xml, application/xml;q=0.9, text/xml;q=0.9, */*;q=0.5"
_GUID_SAFE = "!$'()*+,;:@/?-._~"
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_LANG = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
_DEFAULT_PORT = {"http": 80, "https": 443}


class FeedError(Exception):
    """The document is not a podcast feed this server can read."""


@dataclass(frozen=True)
class Transcript:
    url: str
    type: str
    language: str | None = None


@dataclass(frozen=True)
class Episode:
    guid: str
    title: str | None = None
    published_at: str | None = None
    duration_seconds: int | None = None
    audio_url: str | None = None
    audio_type: str | None = None
    link: str | None = None
    image: str | None = None
    transcripts: tuple[Transcript, ...] = ()


@dataclass
class Feed:
    url: str
    title: str | None = None
    author: str | None = None
    link: str | None = None
    language: str | None = None
    category: str | None = None
    itunes_image: str | None = None
    rss_image: str | None = None
    episodes: list[Episode] = field(default_factory=list)

    @property
    def image(self) -> str | None:
        """The show's cover: the first usable (https) of <itunes:image href>, then <image><url>."""
        return _first_cover(self.itunes_image, self.rss_image)

    def cover(self, ep: Episode) -> str | None:
        """The episode's own cover, else the show's: the first usable (https) one."""
        return _first_cover(ep.image, self.itunes_image, self.rss_image)


def _first_cover(*candidates: str | None) -> str | None:
    # An http: (or otherwise unusable) image is skipped, not upgraded.
    return next((c for c in candidates if thumbnail_url(c)), None)


# ---------------------------------------------------------------- links


def normalize_url(url: SplitResult, *, keep_fragment: bool = False) -> str | None:
    """Lower-case scheme and host, no default port, '/' for an empty path. None if not http(s)."""
    scheme = url.scheme.lower()
    host = (url.hostname or "").lower().rstrip(".")
    if scheme not in _DEFAULT_PORT or not host or url.username or url.password:
        return None
    try:
        port = url.port
    except ValueError:
        return None
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port in (None, _DEFAULT_PORT[scheme]) else f"{host}:{port}"
    return urlunsplit(
        (
            scheme,
            netloc,
            url.path or "/",
            url.query,
            url.fragment if keep_fragment else "",
        )
    )


def https_form(url: str) -> str:
    """items.canonical_url must be https: an http link is given in its https form."""
    return "https://" + url[len("http://") :] if url.startswith("http://") else url


def episode_link(feed_url: str, guid: str) -> str:
    return f"{feed_url}#guid={quote(guid, safe=_GUID_SAFE)}"


def split_episode_link(platform_id: str) -> tuple[str, str] | None:
    """(feed URL, guid) of an episode link, or None for an audio file link."""
    feed, sep, frag = platform_id.partition("#")
    if not sep or not frag.startswith("guid="):
        return None
    return feed, unquote(frag[5:])


def _good_guid(guid: str) -> bool:
    return 0 < len(guid) <= MAX_GUID and not _CONTROL.search(guid)


def is_audio_path(path: str) -> bool:
    return path.lower().endswith(AUDIO_EXTENSIONS)


# ---------------------------------------------------------------- parsing


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _ns(tag: object) -> str:
    return (
        tag[1:].split("}", 1)[0].lower()
        if isinstance(tag, str) and tag.startswith("{")
        else ""
    )


def _is_itunes(tag: object) -> bool:
    return "itunes.com/dtds" in _ns(tag)


def _is_podcast_ns(tag: object) -> bool:
    ns = _ns(tag)
    return "podcastindex" in ns or "podcast-namespace" in ns


def _text(el: ET.Element, limit: int) -> str | None:
    return clean_text(" ".join("".join(el.itertext()).split()), limit)


def _http_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip()
    if len(v) > 2048 or _CONTROL.search(v) or " " in v:
        return None
    try:
        u = urlsplit(v)
    except ValueError:
        return None
    return (
        normalize_url(u, keep_fragment=True)
        if u.scheme.lower() in _DEFAULT_PORT
        else None
    )


def _image_ref(value: object) -> str | None:
    """An image address as the feed gives it (blank means none). Checked by Feed.cover and again by the server."""
    return (value.strip() or None) if isinstance(value, str) else None


def parse_duration(value: object) -> int | None:
    """itunes:duration: seconds ("3723", "3723.4") or clock time ("1:02:03", "62:03")."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    if re.fullmatch(r"\d{1,7}(\.\d+)?", v):
        seconds = int(float(v))
    elif re.fullmatch(r"\d{1,4}(:\d{1,2}){1,2}(\.\d+)?", v):
        seconds = 0
        for p in v.split(".", 1)[0].split(":"):
            seconds = seconds * 60 + int(p)
    else:
        return None
    return seconds if 0 < seconds <= 864000 else None


def parse_date(value: object) -> str | None:
    """RFC 822 pubDate to ISO 8601 with an offset (UTC when the feed gives none)."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        d = parsedate_to_datetime(value.strip())
    except TypeError, ValueError, IndexError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    if not 1900 <= d.year <= 9999:
        return None
    return d.replace(microsecond=0).isoformat()


def language_of(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip().replace("_", "-")
    return v if _LANG.match(v) and len(v) <= 35 else None


def _episode(item: ET.Element) -> Episode | None:
    title = guid = pub = link = audio = audio_type = image = None
    duration: int | None = None
    transcripts: list[Transcript] = []
    for child in item:
        name = _local(child.tag)
        if name == "title" and not _ns(child.tag):
            title = _text(child, 500)
        elif name == "guid" and not _ns(child.tag):
            guid = (child.text or "").strip()
        elif name == "pubDate":
            pub = parse_date(child.text)
        elif name == "link" and not _ns(child.tag):
            link = _http_url(child.text)
        elif name == "enclosure" and audio is None:
            audio = _http_url(child.get("url"))
            audio_type = clean_text(child.get("type"), 100)
        elif name == "duration" and _is_itunes(child.tag):
            duration = parse_duration(child.text)
        elif name == "image" and _is_itunes(child.tag) and image is None:
            image = _image_ref(child.get("href"))
        elif name == "transcript" and _is_podcast_ns(child.tag):
            url = _http_url(child.get("url"))
            if url:
                transcripts.append(
                    Transcript(
                        url,
                        clean_text(child.get("type"), 100) or "",
                        language_of(child.get("language")),
                    )
                )
    # Podcast apps fall back to the enclosure URL when an item has no guid.
    guid = guid or audio
    if not guid or not _good_guid(guid):
        return None
    return Episode(
        guid=guid,
        title=title,
        published_at=pub,
        duration_seconds=duration,
        audio_url=audio,
        audio_type=audio_type,
        link=link,
        image=image,
        transcripts=tuple(transcripts),
    )


def parse_feed(data: bytes, feed_url: str) -> Feed:
    """Read an RSS 2.0 podcast feed. Items are parsed one by one and dropped, so a big feed stays small."""
    # Entity declarations are how XML bombs work; no podcast feed needs one.
    if re.search(rb"<!ENTITY", data, re.I):
        raise FeedError("the feed declares XML entities, which are not read")
    feed = Feed(url=feed_url)
    parser: ET.XMLPullParser[ET.Element] = ET.XMLPullParser(events=("start", "end"))
    stack: list[ET.Element] = []
    view = memoryview(data)
    try:
        for start in range(0, max(len(data), 1), 65536):
            parser.feed(bytes(view[start : start + 65536]))
            _drain(parser, stack, feed)
        parser.close()
        _drain(parser, stack, feed)
    except ET.ParseError as e:
        raise FeedError("the feed is not well-formed XML") from e
    return feed


def _drain(
    parser: ET.XMLPullParser[ET.Element], stack: list[ET.Element], feed: Feed
) -> None:
    for got in parser.read_events():
        event, el = cast(tuple[str, object], got)
        if not isinstance(el, ET.Element):
            continue  # only start and end events are asked for
        if event == "start":
            if not stack and _local(el.tag) != "rss":
                raise FeedError("this is not an RSS podcast feed")
            stack.append(el)
            continue
        stack.pop()
        parent = _local(stack[-1].tag) if stack else ""
        if parent != "channel" or len(stack) != 2:
            continue
        name = _local(el.tag)
        if name == "item":
            ep = _episode(el)
            if ep:
                feed.episodes.append(ep)
            el.clear()
            stack[-1].remove(el)
        elif name == "title" and not _ns(el.tag):
            feed.title = _text(el, 300)
        elif name == "link" and not _ns(el.tag):
            feed.link = _http_url(el.text)
        elif name == "language":
            feed.language = language_of(el.text)
        elif name == "author" and _is_itunes(el.tag):
            feed.author = _text(el, 300)
        elif name == "category" and _is_itunes(el.tag) and feed.category is None:
            feed.category = clean_text(el.get("text"), 100)
        elif name == "image" and _is_itunes(el.tag) and feed.itunes_image is None:
            feed.itunes_image = _image_ref(el.get("href"))
        elif name == "image" and not _ns(el.tag) and feed.rss_image is None:
            url = next(
                (c for c in el if _local(c.tag) == "url" and not _ns(c.tag)), None
            )
            feed.rss_image = _image_ref(url.text if url is not None else None)


# ---------------------------------------------------------------- the provider


class PodcastFeedProvider:
    platform = PLATFORM
    resolvable = True

    def __init__(self, resolve_host: Resolver = system_resolve):
        self.resolve_host = resolve_host

    def match(self, url: SplitResult) -> LinkMatch | None:
        frag = url.fragment
        if frag.startswith("guid="):
            guid = unquote(frag[5:])
            feed = normalize_url(url)
            if not feed or not _good_guid(guid):
                return None
            pid = episode_link(feed, guid)
        elif is_audio_path(url.path):
            pid = normalize_url(url) or ""
        else:
            return None
        if not pid or len(pid) > MAX_ID:
            return None
        return LinkMatch(self.platform, pid, https_form(pid), "audio")

    async def fetch_feed(self, feed_url: str, http: httpx.AsyncClient) -> Feed:
        """Fetch and parse a feed. ResolveError when it cannot be read now, ItemNotFound when it is gone."""
        try:
            got = await safe_fetch(
                http,
                feed_url,
                max_bytes=MAX_FEED_BYTES,
                accept=FEED_ACCEPT,
                resolve=self.resolve_host,
            )
        except BlockedURL as e:
            raise ItemNotFound(f"That feed cannot be read: {e}.") from e
        except FetchFailed as e:
            raise ResolveError(f"The feed could not be read: {e}.") from e
        if got.status in (404, 410):
            raise ItemNotFound("The feed's host says there is no such feed.")
        if got.status != 200:
            raise ResolveError(f"The feed's host answered {got.status}.")
        try:
            return parse_feed(got.body, feed_url)
        except FeedError as e:
            raise ItemNotFound(
                f"That link is not a podcast feed this server can read: {e}."
            ) from e

    async def resolve(self, match: LinkMatch, http: httpx.AsyncClient) -> ItemMetadata:
        parts = split_episode_link(match.platform_id)
        if parts is None:
            return await self._resolve_audio(match.platform_id, http)
        feed_url, guid = parts
        feed = await self.fetch_feed(feed_url, http)
        ep = next((e for e in feed.episodes if e.guid == guid), None)
        if ep is None:
            raise ItemNotFound("The feed has no episode with this guid.")
        return self.metadata(feed, ep)

    def metadata(self, feed: Feed, ep: Episode) -> ItemMetadata:
        # No aliases: a feed is written by whoever hosts it, so its enclosure URL
        # may name another show's audio file. Storing it as an alias would let
        # that feed take over (or rename) the shared item for that file.
        # Where "Open" goes, and what timestamps link to (as #t=<seconds>): the
        # audio file if it is served over https, else the episode's page.
        canonical = next(
            (
                u
                for u in (ep.audio_url, ep.link, feed.link)
                if u and u.startswith("https://")
            ),
            None,
        )
        return ItemMetadata(
            title=ep.title,
            creator=feed.title or feed.author,
            duration_seconds=ep.duration_seconds,
            language=feed.language,
            creator_id=feed.url,
            creator_url=feed.link
            if feed.link and feed.link.startswith("https://")
            else None,
            published_at=ep.published_at,
            source_category=feed.category,
            canonical_url=canonical,
            # The first https cover, as the feed gives it; the server checks it again.
            thumbnail_url=feed.cover(ep),
        )

    async def _resolve_audio(self, url: str, http: httpx.AsyncClient) -> ItemMetadata:
        """An audio file named directly: ask for its headers only. There is no feed to read."""
        try:
            got = await safe_fetch(
                http, url, method="HEAD", max_bytes=0, resolve=self.resolve_host
            )
        except BlockedURL as e:
            raise ItemNotFound(f"That audio link cannot be used: {e}.") from e
        except FetchFailed as e:
            raise ResolveError(f"The audio file's host did not answer: {e}.") from e
        if got.status in (404, 410):
            raise ItemNotFound("The host says there is no such audio file.")
        if got.status >= 400:
            # Many hosts refuse HEAD (403, 405); the file may still be there.
            raise ResolveError(f"The audio file's host answered {got.status}.")
        return ItemMetadata()
