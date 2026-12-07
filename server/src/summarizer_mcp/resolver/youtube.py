"""YouTube: every link shape the transcript script and the library page accept."""

from __future__ import annotations

import re
from urllib.parse import SplitResult, parse_qs

import httpx

from .base import (
    ItemMetadata,
    ItemNotFound,
    LinkMatch,
    ResolveError,
    bare_host,
    path_parts,
)

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PATH_KINDS = ("shorts", "live", "embed", "v", "e")
OEMBED_URL = "https://www.youtube.com/oembed"
# YouTube serves every video's thumbnail at a fixed address; mqdefault is 16:9.
# The library page and the backfill migration build the same address.
THUMBNAIL_URL = "https://i.ytimg.com/vi/{}/mqdefault.jpg"
CHANNEL_URL = re.compile(
    r"^https://www\.youtube\.com/(?:@[\w.-]{1,100}|channel/UC[\w-]{22}|c/[\w.-]{1,100}|user/[\w.-]{1,100})$"
)


def clean_text(value: object, limit: int) -> str | None:
    """Metadata from a platform is data: one line, no control characters, capped."""
    if not isinstance(value, str):
        return None
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()[:limit].strip()
    return text or None


def channel_url(value: object) -> str | None:
    """oEmbed's author_url, if it is a plain link to a YouTube channel."""
    if not isinstance(value, str):
        return None
    url = value.strip().replace("http://", "https://", 1)
    return url if CHANNEL_URL.match(url) else None


class YouTubeProvider:
    platform = "youtube"
    resolvable = True

    def _make(self, video_id: str) -> LinkMatch | None:
        if not VIDEO_ID.match(video_id or ""):
            return None
        return LinkMatch(
            "youtube", video_id, f"https://www.youtube.com/watch?v={video_id}", "video"
        )

    def match_bare_id(self, text: str) -> LinkMatch | None:
        return self._make(text)

    def match(self, url: SplitResult) -> LinkMatch | None:
        host = bare_host(url, ("www.", "m.", "music."))
        parts = path_parts(url)
        if host == "youtu.be":
            return self._make(parts[0]) if parts else None
        if host not in ("youtube.com", "youtube-nocookie.com"):
            return None
        query = parse_qs(url.query)
        if "v" in query:
            return self._make(query["v"][0])
        if len(parts) >= 2 and parts[0] in _PATH_KINDS:
            return self._make(parts[1])
        return None

    async def resolve(self, match: LinkMatch, http: httpx.AsyncClient) -> ItemMetadata:
        try:
            r = await http.get(
                OEMBED_URL, params={"format": "json", "url": match.canonical_url}
            )
        except httpx.HTTPError as e:
            raise ResolveError(f"YouTube did not answer ({type(e).__name__})") from e
        if r.status_code in (400, 404):
            raise ItemNotFound("YouTube has no video with this id")
        # Built from the id, not taken from oEmbed: the same address whatever oEmbed says.
        thumbnail = THUMBNAIL_URL.format(match.platform_id)
        if r.status_code in (401, 403):
            # Private, or embedding switched off. The video exists; it just has no public card.
            return ItemMetadata(thumbnail_url=thumbnail)
        if r.status_code != 200:
            raise ResolveError(f"YouTube answered {r.status_code}")
        try:
            data = r.json()
        except ValueError as e:
            raise ResolveError("YouTube sent something that is not JSON") from e
        if not isinstance(data, dict):
            raise ResolveError("YouTube sent an unexpected answer")
        return ItemMetadata(
            title=clean_text(data.get("title"), 500),
            creator=clean_text(data.get("author_name"), 300),
            creator_url=channel_url(data.get("author_url")),
            thumbnail_url=thumbnail,
        )
