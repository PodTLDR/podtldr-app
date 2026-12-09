"""Apple Podcasts: an episode link is stored as the same episode picked from its public feed.

``podcasts.apple.com/<cc>/podcast/<slug>/id<show>?i=<episode>`` names an episode
in Apple's catalog. Almost every Apple show is a public RSS feed underneath, so
the link is turned into that feed's episode (``podcast``,
``<feed URL>#guid=<guid>``), the same item the feed picker gives. The plugin then
needs nothing new, and a person who adds the episode from Apple and from the feed
gets one item, not two.

Finding the feed and the guid:

1. The iTunes lookup by **show** id
   (``itunes.apple.com/lookup?id=<show>&entity=podcastEpisode&limit=200``)
   lists the show's latest 200 episodes, each with ``trackId`` (the ``?i=``
   value), ``episodeGuid``, ``feedUrl``, ``episodeUrl`` (the audio) and
   ``artworkUrl600``. Looking up the episode id itself returns nothing.
2. For an older episode, the episode page carries a
   ``<script type="application/json" id="serialized-server-data">`` block with
   the episode's ``guid``, its show's ``feedUrl`` and its ``streamUrl``. Only
   that block is read, and only as a fallback, because Apple can change the page.
3. The feed is read through ``PodcastFeedProvider`` (so through ``netguard``).
   If the feed was read and the guid is not in it (some feeds list only the
   latest few episodes), the episode's audio link is stored instead, as a
   pasted audio link is: with no title, show or artwork, and with no Apple
   alias, because that file may belong to another show (see ``from_feed``). A feed that cannot be read
   refuses the link and stores nothing, so a later try can still find the
   feed episode.

A show with no feed (Apple-only or subscriber-only audio) cannot be summarized
from here and is refused.

Every Apple request goes through ``netguard.safe_fetch`` too, with a short
deadline, even though the hosts are fixed.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from urllib.parse import SplitResult, parse_qs, urlencode, urlsplit

import httpx

from .base import (
    ItemMetadata,
    ItemNotFound,
    LinkMatch,
    ResolveError,
    bare_host,
    parse_link,
    path_parts,
)
from .feed import (
    PodcastFeedProvider,
    episode_link,
    is_audio_path,
    normalize_url,
    parse_duration,
)
from .netguard import BlockedURL, FetchFailed, safe_fetch
from .youtube import clean_text

PLATFORM = "apple_podcasts"
LOOKUP_URL = "https://itunes.apple.com/lookup"
LOOKUP_LIMIT = 200  # the most the lookup returns
MAX_LOOKUP_BYTES = 8 * 1024 * 1024
MAX_PAGE_BYTES = 4 * 1024 * 1024
DEADLINE = 8.0
APPLE_ONLY = "This episode's audio is only available inside Apple Podcasts."
NOT_IN_FEED = (
    "This episode is no longer in its show's feed, and Apple names no audio "
    "file for it that can be read here."
)
_PAGE_DATA = re.compile(
    rb'<script[^>]*\bid="serialized-server-data"[^>]*>(.*?)</script>', re.S
)
_MAX_NODES = 200_000  # how much of the page's JSON is walked before giving up


@dataclass(frozen=True)
class AppleEpisode:
    """What Apple says about one episode. Any field may be missing."""

    feed_url: str | None = None
    guid: str | None = None
    audio_url: str | None = None
    title: str | None = None
    show: str | None = None
    duration_seconds: int | None = None
    published_at: str | None = None
    artwork: str | None = None

    def fill(self, other: AppleEpisode | None) -> AppleEpisode:
        """This record, with gaps filled from other."""
        if other is None:
            return self
        return AppleEpisode(
            **{
                k: getattr(self, k) or getattr(other, k)
                for k in self.__dataclass_fields__
            }
        )


@dataclass(frozen=True)
class Resolved:
    """The item an Apple link stands for, and its metadata."""

    item: LinkMatch
    metadata: ItemMetadata


def _link(value: object) -> str | None:
    """An http(s) link, normalised the way the feed provider does, or None."""
    if not isinstance(value, str):
        return None
    url = parse_link(value)
    return normalize_url(url) if url and "://" in value else None


def _date(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        d = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return d.replace(microsecond=0).isoformat() if 1900 <= d.year <= 9999 else None


def _seconds(value: object, scale: int = 1) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return parse_duration(str(int(value // scale)))


def _guid(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def apple_parts(canonical_url: str) -> tuple[str, str, str | None]:
    """(show id, episode id, country code) from a match's canonical URL."""
    u = urlsplit(canonical_url)
    parts = path_parts(u)
    show = next(p[2:] for p in parts if p.startswith("id"))
    country = parts[0] if parts and re.fullmatch(r"[a-z]{2}", parts[0]) else None
    return show, parse_qs(u.query)["i"][0], country


# ---------------------------------------------------------------- Apple's answers


def episode_from_lookup(data: object, show: str, episode: str) -> AppleEpisode | None:
    """The episode in an iTunes lookup answer, with the show's feed and artwork as fallbacks.

    None when the episode is not in the answer (the lookup lists only the latest 200)."""
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return None
    show_row = AppleEpisode()
    found: AppleEpisode | None = None
    for r in results:
        if not isinstance(r, dict) or str(r.get("collectionId")) != show:
            continue
        row = AppleEpisode(
            feed_url=_link(r.get("feedUrl")),
            show=clean_text(r.get("collectionName"), 300),
            artwork=_link(r.get("artworkUrl600")),
        )
        if r.get("wrapperType") == "track" and r.get("kind") == "podcast":
            show_row = row
        elif (
            r.get("wrapperType") == "podcastEpisode"
            and str(r.get("trackId")) == episode
        ):
            found = replace(
                row,
                guid=_guid(r.get("episodeGuid")),
                audio_url=_link(r.get("episodeUrl")),
                title=clean_text(r.get("trackName"), 500),
                duration_seconds=_seconds(r.get("trackTimeMillis"), 1000),
                published_at=_date(r.get("releaseDate")),
            )
    if found:
        return found.fill(show_row)
    # Not among the latest 200: the show's feed may still be needed.
    return show_row if show_row != AppleEpisode() else None


def episode_from_page(html: bytes, show: str, episode: str) -> AppleEpisode | None:
    """The episode in an episode page's serialized-server-data block, or None."""
    m = _PAGE_DATA.search(html)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except ValueError, RecursionError:
        return None
    stack: list[Any] = [data]
    seen = 0
    while stack and seen < _MAX_NODES:
        node = stack.pop()
        seen += 1
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        if str(node.get("contentId")) == episode and _guid(node.get("guid")):
            return _page_episode(node, show)
        stack.extend(v for v in node.values() if isinstance(v, dict | list))
    return None


def _page_episode(node: dict[str, Any], show: str) -> AppleEpisode:
    # The episode's own show, even when the link named another: Apple goes by the
    # episode id (it redirects such a link to the right show), and so does this.
    offers = [
        o
        for o in (node.get("showOffer"), node.get("podcastOffer"))
        if isinstance(o, dict) and o.get("feedUrl")
    ]
    offer = next((o for o in offers if str(o.get("adamId")) == show), None)
    offer = offer or (offers[0] if offers else {})
    artwork = node.get("episodeArtwork") or node.get("artwork")
    template = artwork.get("template") if isinstance(artwork, dict) else None
    return AppleEpisode(
        feed_url=_link(offer.get("feedUrl")),
        guid=_guid(node.get("guid")),
        audio_url=_link(node.get("streamUrl")),
        title=clean_text(node.get("title"), 500),
        show=clean_text(offer.get("title"), 300),
        duration_seconds=_seconds(node.get("duration")),
        published_at=_date(node.get("releaseDate")),
        artwork=_link(
            template.replace("{w}", "600").replace("{h}", "600").replace("{f}", "jpg")
        )
        if isinstance(template, str)
        else None,
    )


# ---------------------------------------------------------------- the provider


class ApplePodcastsProvider:
    """podcasts.apple.com/<cc>/podcast/<slug>/id<show>?i=<episode>. A show link alone is not an item."""

    platform = PLATFORM
    resolvable = True
    # An Apple link is never an item of its own: resolve() names the feed item it
    # stands for (ItemMetadata.stored_as), and nothing is stored if it cannot.
    stored_elsewhere = True

    def __init__(self, feeds: PodcastFeedProvider):
        self.feeds = feeds

    def match(self, url: SplitResult) -> LinkMatch | None:
        of = self.show_of(url)
        episode = parse_qs(url.query).get("i", [""])[0]
        if not of or not re.fullmatch(r"\d{1,20}", episode):
            return None
        # The storefront (country code) picks which catalog the lookup and the
        # page read: a show sold in one country only is not in the others.
        show, cc = of
        prefix = f"/{cc}" if cc else ""
        return LinkMatch(
            self.platform,
            episode,
            f"https://podcasts.apple.com{prefix}/podcast/id{show}?i={episode}",
            "audio",
        )

    def show_of(self, url: SplitResult) -> tuple[str, str | None] | None:
        """(show id, country code) of any Apple show or episode link, or None."""
        parts = path_parts(url)
        if bare_host(url) != "podcasts.apple.com" or "podcast" not in parts:
            return None
        show = next((p[2:] for p in parts if re.fullmatch(r"id\d{1,20}", p)), None)
        cc = parts[0].lower() if re.fullmatch(r"[A-Za-z]{2}", parts[0]) else None
        return (show, cc) if show else None

    async def show_feed(
        self, show: str, country: str | None, http: httpx.AsyncClient
    ) -> str:
        """The feed URL of an Apple show, for the feed picker. ItemNotFound or ResolveError when there is none."""
        query = {"id": show} | ({"country": country} if country else {})
        data = await self._lookup(http, query)
        results = data.get("results") if isinstance(data, dict) else None
        row = next(
            (
                r
                for r in results or []
                if isinstance(r, dict) and str(r.get("collectionId")) == show
            ),
            None,
        )
        if row is None:
            raise ItemNotFound("Apple Podcasts has no such show.")
        feed = _link(row.get("feedUrl"))
        if not feed:
            raise ResolveError(APPLE_ONLY.replace("episode's", "show's"))
        return feed

    async def resolve(self, match: LinkMatch, http: httpx.AsyncClient) -> ItemMetadata:
        return (await self.resolve_item(match, http)).metadata

    async def resolve_item(self, match: LinkMatch, http: httpx.AsyncClient) -> Resolved:
        show, episode, country = apple_parts(match.canonical_url)
        found = await self.from_lookup(show, episode, country, http)
        if found is None or not (found.feed_url and found.guid):
            found = (
                await self.from_page(match, show, episode, http) or AppleEpisode()
            ).fill(found)
        if not (found.guid or found.audio_url):
            raise ItemNotFound("Apple Podcasts has no such episode.")
        if not found.feed_url:
            raise ResolveError(APPLE_ONLY)
        resolved, in_feed = await self.from_feed(found, http)
        aliases = resolved.metadata.aliases
        if in_feed:
            # The alias is Apple's own id for this episode; only Apple assigns it,
            # and a user can only name it. It lets the next Apple link to this
            # episode resolve without asking anyone.
            # Never for the bare audio fallback: that item has no title, so the
            # Apple link is looked up again next time, and once the feed lists the
            # guid the feed episode's details would follow the alias onto the
            # audio item, renaming whichever show's file it is for everyone.
            aliases = (*aliases, (PLATFORM, match.platform_id))
        return Resolved(
            resolved.item,
            replace(resolved.metadata, aliases=aliases, stored_as=resolved.item),
        )

    async def _get(
        self, http: httpx.AsyncClient, url: str, max_bytes: int, accept: str
    ) -> tuple[int, bytes]:
        try:
            got = await safe_fetch(
                http,
                url,
                max_bytes=max_bytes,
                accept=accept,
                deadline=DEADLINE,
                resolve=self.feeds.resolve_host,
            )
        except (BlockedURL, FetchFailed) as e:
            raise ResolveError(f"Apple Podcasts could not be asked: {e}.") from e
        return got.status, got.body

    async def from_lookup(
        self, show: str, episode: str, country: str | None, http: httpx.AsyncClient
    ) -> AppleEpisode | None:
        query = {"id": show, "entity": "podcastEpisode", "limit": str(LOOKUP_LIMIT)}
        if country:
            query["country"] = country
        return episode_from_lookup(await self._lookup(http, query), show, episode)

    async def _lookup(self, http: httpx.AsyncClient, query: dict[str, str]) -> object:
        status, body = await self._get(
            http,
            f"{LOOKUP_URL}?{urlencode(query)}",
            MAX_LOOKUP_BYTES,
            "application/json",
        )
        if status != 200:
            raise ResolveError(f"Apple Podcasts answered {status}.")
        try:
            return json.loads(body)
        except ValueError as e:
            raise ResolveError("Apple Podcasts sent an answer that is not JSON.") from e

    async def from_page(
        self, match: LinkMatch, show: str, episode: str, http: httpx.AsyncClient
    ) -> AppleEpisode | None:
        status, body = await self._get(
            http, match.canonical_url, MAX_PAGE_BYTES, "text/html"
        )
        if status in (404, 410):
            return None
        if status != 200:
            raise ResolveError(f"Apple Podcasts answered {status}.")
        # An unknown episode id redirects to the show's page, which has no such episode.
        return episode_from_page(body, show, episode)

    async def from_feed(
        self, found: AppleEpisode, http: httpx.AsyncClient
    ) -> tuple[Resolved, bool]:
        """(item, True) for the feed episode with this guid, else (only if the feed was read and lacks it) (audio link, False).

        ResolveError when the feed cannot be read: nothing is stored then, so the
        Apple id is never tied to a stand-in while its feed episode may exist."""
        feed_url = found.feed_url or ""
        try:
            async with asyncio.timeout(DEADLINE):
                feed = await self.feeds.fetch_feed(feed_url, http)
        except TimeoutError as e:
            raise ResolveError("The show's feed took too long to answer.") from e
        except (ItemNotFound, ResolveError) as e:
            raise ResolveError(f"The show's feed could not be read. {e}") from e
        ep = next((e for e in feed.episodes if e.guid == found.guid), None)
        if ep and (m := self._feed_match(episode_link(feed_url, ep.guid))):
            # Stored under the feed's own key, <feed URL>#guid=<guid>, and described
            # by that feed alone: exactly what a feed pick of this episode writes.
            # Apple only says which feed and guid; the feed speaks for itself.
            meta = self.feeds.metadata(feed, ep)
            # Apple's artwork only when the feed has none of its own, so the
            # shared thumbnail does not flip between the two.
            return Resolved(
                m, replace(meta, thumbnail_url=meta.thumbnail_url or found.artwork)
            ), True
        m = self._feed_match(found.audio_url)
        if m is None or not is_audio_path(urlsplit(m.platform_id).path):
            raise ResolveError(NOT_IN_FEED)
        # Not in the feed (it lists only its latest episodes): the audio file is the
        # item, stored the way a pasted audio link is, with no title, show, artwork
        # or feed. Apple's episodeUrl is whatever enclosure the podcaster gave it,
        # so it may be another show's file, and items are shared: describing it
        # here would rename that show's item for everyone (see feed.py). The
        # summary supplies the title later.
        return Resolved(m, ItemMetadata()), False

    def _feed_match(self, link: str | None) -> LinkMatch | None:
        url = parse_link(link) if link else None
        return self.feeds.match(url) if url else None
