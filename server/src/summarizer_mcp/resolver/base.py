"""Link resolver: the provider interface and the registry.

A provider has two steps:

* ``match(url)`` is pure. It looks at an already parsed link and says "this is
  mine, here is the platform id and the canonical URL", or returns ``None``.
* ``resolve(match, http)`` may use the network to fetch metadata (title,
  creator). It never fetches transcripts or audio; that is the skill's job on
  the user's machine.

A provider that can only match yet sets ``resolvable = False``. Its links are
recognised (so the server can say "not supported yet" instead of "not a link")
but cannot be queued.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import SplitResult, urlsplit

import httpx

MediaType = Literal["video", "audio"]
MAX_LINK_LENGTH = 2048
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class LinkMatch:
    platform: str
    platform_id: str
    canonical_url: str
    media_type: MediaType


@dataclass(frozen=True)
class ItemMetadata:
    title: str | None = None
    creator: str | None = None
    duration_seconds: int | None = None
    language: str | None = None
    # The creator's id on this platform: a channel id, a show id, or a feed URL.
    creator_id: str | None = None
    creator_url: str | None = None
    # ISO 8601, a date or a date and time.
    published_at: str | None = None
    # The platform's own category or genre, as the platform words it.
    source_category: str | None = None
    # An https link to the item's thumbnail or cover art. The server stores it only
    # if it passes models.thumbnail_url (https, no other scheme); otherwise none.
    thumbnail_url: str | None = None
    # Other (platform, platform_id) pairs that mean the same item.
    aliases: tuple[tuple[str, str], ...] = ()
    # A better link to open than the one match() could build without the network
    # (a podcast episode's audio file). Used only when the item is first stored.
    canonical_url: str | None = None
    # The item this link stands for when it is stored under another platform's
    # key: an Apple Podcasts episode is stored as its feed episode, with the
    # Apple id among the aliases. None: the link's own match is the item.
    stored_as: LinkMatch | None = None


class ResolveError(Exception):
    """The platform could not be asked right now (network, 5xx, rate limit)."""


class ItemNotFound(Exception):
    """The platform says there is no such item."""


class Provider(Protocol):
    platform: str
    resolvable: bool

    def match(self, url: SplitResult) -> LinkMatch | None: ...

    async def resolve(
        self, match: LinkMatch, http: httpx.AsyncClient
    ) -> ItemMetadata: ...


def parse_link(text: str) -> SplitResult | None:
    """Turn user text into a parsed http(s) URL, or None. Pure."""
    s = text.strip()
    if not s or len(s) > MAX_LINK_LENGTH or _CONTROL.search(s) or " " in s:
        return None
    if "://" not in s:
        s = "https://" + s
    try:
        url = urlsplit(s)
        host = url.hostname
        _ = url.port  # raises ValueError on a bad port
    except ValueError:
        return None
    if (
        url.scheme.lower() not in ("http", "https")
        or not host
        or url.username
        or url.password
    ):
        return None
    return url


def bare_host(url: SplitResult, strip: tuple[str, ...] = ("www.",)) -> str:
    host = (url.hostname or "").lower().rstrip(".")
    for prefix in strip:
        if host.startswith(prefix):
            return host[len(prefix) :]
    return host


def path_parts(url: SplitResult) -> list[str]:
    return [p for p in url.path.split("/") if p]


class Registry:
    def __init__(self, providers: list[Provider]):
        self.providers = list(providers)
        self._by_platform = {p.platform: p for p in self.providers}

    @property
    def platforms(self) -> list[str]:
        return [p.platform for p in self.providers]

    @property
    def resolvable_platforms(self) -> list[str]:
        return [p.platform for p in self.providers if p.resolvable]

    def provider(self, platform: str) -> Provider:
        return self._by_platform[platform]

    def match(self, text: str) -> LinkMatch | None:
        """Pure: which item does this link (or bare id) point at?"""
        if not isinstance(text, str):
            return None
        for p in self.providers:
            bare = getattr(p, "match_bare_id", None)
            if bare and (m := bare(text.strip())):
                return m
        url = parse_link(text)
        if url is None:
            return None
        for p in self.providers:
            if m := p.match(url):
                return m
        return None

    async def resolve(self, match: LinkMatch, http: httpx.AsyncClient) -> ItemMetadata:
        return await self.provider(match.platform).resolve(match, http)
