"""Platforms planned for later phases. Link matching only; nothing here resolves.

Podcast RSS feeds are in feed.py and Apple Podcasts in apple.py. Bilibili's
b23.tv short links need a redirect lookup, so they are not matched.

Thumbnails: none of these platforms has an image address that can be built
from an id, so when a provider here becomes resolvable its ``resolve`` must
set ``ItemMetadata.thumbnail_url`` from the platform's own metadata:

* Xiaoyuzhou: the episode's cover image (falling back to the podcast's).
* Bilibili: the video's cover (``pic`` in the view API).
* Spotify: the episode's image from the oEmbed or Web API answer.

(Apple Podcasts takes ``artworkUrl600`` from the iTunes lookup by *show* id,
``lookup?id=<show>&entity=podcastEpisode``. A lookup by the episode id returns
no results, with or without ``entity``.)

Pass the address as the platform gives it. The server keeps only an https one
(``models.thumbnail_url``) and stores none otherwise; an ``http:`` address is
not upgraded.
"""

from __future__ import annotations

import re
from urllib.parse import SplitResult, parse_qs

import httpx

from .base import ItemMetadata, LinkMatch, bare_host, path_parts


class _MatchOnly:
    resolvable = False

    async def resolve(self, match: LinkMatch, http: httpx.AsyncClient) -> ItemMetadata:
        raise NotImplementedError(f"{match.platform} links cannot be resolved yet")


class XiaoyuzhouProvider(_MatchOnly):
    platform = "xiaoyuzhou"

    def match(self, url: SplitResult) -> LinkMatch | None:
        parts = path_parts(url)
        if (
            bare_host(url) != "xiaoyuzhoufm.com"
            or len(parts) != 2
            or parts[0] != "episode"
        ):
            return None
        if not re.fullmatch(r"[0-9a-f]{24}", parts[1]):
            return None
        return LinkMatch(
            self.platform,
            parts[1],
            f"https://www.xiaoyuzhoufm.com/episode/{parts[1]}",
            "audio",
        )


class BilibiliProvider(_MatchOnly):
    """bilibili.com/video/BV…, with ?p=N for one part of a multi-part video."""

    platform = "bilibili"

    def match(self, url: SplitResult) -> LinkMatch | None:
        parts = path_parts(url)
        if (
            bare_host(url, ("www.", "m.")) != "bilibili.com"
            or len(parts) < 2
            or parts[0] != "video"
        ):
            return None
        if not re.fullmatch(r"BV[0-9A-Za-z]{10}", parts[1]):
            return None
        page = parse_qs(url.query).get("p", ["1"])[0]
        if not re.fullmatch(r"[1-9]\d{0,3}", page):
            page = "1"
        if page == "1":
            return LinkMatch(
                self.platform,
                parts[1],
                f"https://www.bilibili.com/video/{parts[1]}",
                "video",
            )
        return LinkMatch(
            self.platform,
            f"{parts[1]}/p{page}",
            f"https://www.bilibili.com/video/{parts[1]}?p={page}",
            "video",
        )


class SpotifyProvider(_MatchOnly):
    """open.spotify.com/episode/<22 chars>, with an optional /intl-xx/ prefix."""

    platform = "spotify"

    def match(self, url: SplitResult) -> LinkMatch | None:
        parts = path_parts(url)
        if parts and re.fullmatch(r"intl-[a-z]{2}", parts[0]):
            parts = parts[1:]
        if (
            bare_host(url) != "open.spotify.com"
            or len(parts) != 2
            or parts[0] != "episode"
        ):
            return None
        if not re.fullmatch(r"[0-9A-Za-z]{22}", parts[1]):
            return None
        return LinkMatch(
            self.platform,
            parts[1],
            f"https://open.spotify.com/episode/{parts[1]}",
            "audio",
        )
