"""Apple Podcasts: an episode link resolves to the same item as that episode picked from its feed."""

from __future__ import annotations

import asyncio
import json
from urllib.parse import urlsplit

import httpx
import pytest

from summarizer_mcp.resolver import ItemNotFound, ResolveError, default_registry
from summarizer_mcp.resolver import apple as apple_mod
from summarizer_mcp.resolver.apple import (
    APPLE_ONLY,
    NOT_IN_FEED,
    AppleEpisode,
    ApplePodcastsProvider,
    episode_from_lookup,
    episode_from_page,
)
from summarizer_mcp.resolver.base import ItemMetadata
from summarizer_mcp.resolver.feed import PodcastFeedProvider, episode_link

PUBLIC_IP = "93.184.215.14"
SHOW, EPISODE = "1528594034", "1000700000001"
OLD_EPISODE = "1000500000009"  # not in the lookup: only on its page
FEED = "https://feeds.example.com/show.xml"
GUID = "4e573fc5-f8ff-404c-af6e-a003d8835d31"
OLD_GUID = "tag:example.com,2020:old"
AUDIO = "https://cdn.example.com/latest.mp3?aid=rss_feed"
OLD_AUDIO = "https://cdn.example.com/old.mp3"
ART = "https://is1-ssl.mzstatic.com/image/thumb/Podcasts/ep/600x600bb.jpg"
SHOW_ART = "https://is1-ssl.mzstatic.com/image/thumb/Podcasts/show/600x600bb.jpg"
LINK = f"https://podcasts.apple.com/us/podcast/some-episode/id{SHOW}?i={EPISODE}"


async def public(host: str, port: int) -> list[str]:
    return [PUBLIC_IP]


REG = default_registry(public)


def lookup_json(
    *, feed: str | None = FEED, episodes: tuple[dict, ...] | None = None
) -> dict:
    show = {
        "wrapperType": "track",
        "kind": "podcast",
        "collectionId": int(SHOW),
        "trackId": int(SHOW),
        "collectionName": "The Example Show",
        "artworkUrl600": SHOW_ART,
    }
    if feed:
        show["feedUrl"] = feed
    if episodes is None:
        episodes = (
            {
                "wrapperType": "podcastEpisode",
                "kind": "podcast-episode",
                "collectionId": int(SHOW),
                "trackId": int(EPISODE),
                "trackName": "Latest, as Apple names it",
                "episodeGuid": GUID,
                "episodeUrl": AUDIO,
                "trackTimeMillis": 3_723_000,
                "releaseDate": "2026-12-01T10:00:00Z",
                "artworkUrl600": ART,
                **({"feedUrl": feed} if feed else {}),
            },
        )
    return {"resultCount": 1 + len(episodes), "results": [show, *episodes]}


def page_html(episode: str = OLD_EPISODE, feed: str | None = FEED) -> bytes:
    offer = {"title": "The Example Show", "adamId": SHOW}
    if feed:
        offer["feedUrl"] = feed
    data = {
        "data": [
            {
                "data": {
                    "shelves": [
                        {
                            "items": [
                                {
                                    "episodeOffer": {
                                        "contentId": episode,
                                        "guid": OLD_GUID,
                                        "title": "An old episode",
                                        "streamUrl": OLD_AUDIO,
                                        "duration": 2700,
                                        "releaseDate": "2020-03-01T08:00:00Z",
                                        "artwork": {
                                            "template": "https://is1-ssl.mzstatic.com/old/{w}x{h}bb.{f}"
                                        },
                                        "showOffer": offer,
                                    }
                                }
                            ]
                        }
                    ]
                }
            }
        ]
    }
    return (
        b"<html><head>"
        b'<script id=schema:episode type="application/ld+json">{}</script>'
        b'<script type="application/json" id="serialized-server-data">'
        + json.dumps(data).encode()
        + b"</script></head></html>"
    )


def feed_xml(*guids: str) -> bytes:
    items = "".join(
        f"""<item><title>Episode {g}</title><guid>{g}</guid>
        <pubDate>Mon, 01 Dec 2025 10:00:00 GMT</pubDate><itunes:duration>45:00</itunes:duration>
        <enclosure url="https://cdn.example.com/{len(g)}.mp3" type="audio/mpeg"/></item>"""
        for g in guids
    )
    return f"""<?xml version="1.0"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
<title>Example Show (feed)</title><link>https://example.com/show</link><language>en</language>
<itunes:category text="Technology"/>{items}</channel></rss>""".encode()


class Apple:
    """A stub for Apple's two hosts and one feed host, recording every request."""

    def __init__(
        self, lookup=None, page=None, feed: bytes | httpx.Response | None = None
    ):
        self.lookup = lookup if lookup is not None else lookup_json()
        self.page = page
        self.feed = feed if feed is not None else feed_xml(GUID, OLD_GUID)
        self.seen: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host = request.headers["host"]
        assert request.url.host == PUBLIC_IP  # through netguard, pinned
        self.seen.append(f"{host}{request.url.raw_path.decode()}")
        if host == "itunes.apple.com":
            if isinstance(self.lookup, httpx.Response):
                return self.lookup
            return httpx.Response(200, json=self.lookup)
        if host == "podcasts.apple.com":
            if request.url.params.get("i") is None:
                return httpx.Response(200, content=b"<html>show page</html>")
            if self.page is None:  # Apple sends an unknown episode to its show
                return httpx.Response(
                    301,
                    headers={
                        "location": f"https://podcasts.apple.com/us/podcast/x/id{SHOW}"
                    },
                )
            return httpx.Response(200, content=self.page)
        if host == "feeds.example.com":
            if isinstance(self.feed, httpx.Response):
                return self.feed
            return httpx.Response(200, content=self.feed)
        return httpx.Response(404)


async def resolve(link: str, stub: Apple):
    m = REG.match(link)
    assert m is not None and m.platform == "apple_podcasts"
    async with httpx.AsyncClient(transport=httpx.MockTransport(stub)) as http:
        return await REG.resolve(m, http)


# ------------------------------------------------------------------ matching


@pytest.mark.parametrize(
    "link, canon",
    [
        (LINK, f"https://podcasts.apple.com/us/podcast/id{SHOW}?i={EPISODE}"),
        (  # no slug
            f"https://podcasts.apple.com/gb/podcast/id{SHOW}?i={EPISODE}",
            f"https://podcasts.apple.com/gb/podcast/id{SHOW}?i={EPISODE}",
        ),
        (  # iTunes' own links carry &uo=4; an upper-case country is the same store
            f"https://podcasts.apple.com/US/podcast/x/id{SHOW}?i={EPISODE}&uo=4",
            f"https://podcasts.apple.com/us/podcast/id{SHOW}?i={EPISODE}",
        ),
        (  # no country code
            f"podcasts.apple.com/podcast/x/id{SHOW}?uo=4&i={EPISODE}",
            f"https://podcasts.apple.com/podcast/id{SHOW}?i={EPISODE}",
        ),
    ],
)
def test_link_variants(link, canon):
    m = REG.match(link)
    assert m is not None
    assert (m.platform, m.platform_id, m.canonical_url, m.media_type) == (
        "apple_podcasts",
        EPISODE,
        canon,
        "audio",
    )


@pytest.mark.parametrize(
    "link",
    [
        f"https://podcasts.apple.com/us/podcast/some-show/id{SHOW}",  # a show
        f"https://podcasts.apple.com/us/podcast/some-show/id{SHOW}?i=abc",
        f"https://podcasts.apple.com/us/artist/someone/id{SHOW}?i={EPISODE}",
        f"https://example.com/us/podcast/x/id{SHOW}?i={EPISODE}",
    ],
)
def test_not_an_episode(link):
    m = REG.match(link)
    assert m is None or m.platform != "apple_podcasts"


def test_apple_is_resolvable():
    assert "apple_podcasts" in REG.resolvable_platforms


# ------------------------------------------------------------------ resolving


async def test_lookup_hit_is_the_feed_episode():
    stub = Apple()
    meta = await resolve(LINK, stub)
    feed_pick = REG.match(episode_link(FEED, GUID))
    assert meta.stored_as == feed_pick  # the same item as the feed's episode
    assert meta.aliases == (("apple_podcasts", EPISODE),)
    assert meta.title == f"Episode {GUID}"  # the feed's own words come first
    assert meta.creator == "Example Show (feed)"
    assert meta.creator_id == FEED and meta.language == "en"
    assert meta.duration_seconds == 2700 and meta.source_category == "Technology"
    assert meta.thumbnail_url == ART  # artworkUrl600
    assert stub.seen == [
        f"itunes.apple.com/lookup?id={SHOW}&entity=podcastEpisode&limit=200&country=us",
        "feeds.example.com/show.xml",
    ]


async def test_lookup_miss_reads_the_episode_page():
    stub = Apple(page=page_html())
    link = f"https://podcasts.apple.com/podcast/id{SHOW}?i={OLD_EPISODE}"
    meta = await resolve(link, stub)
    assert meta.stored_as == REG.match(episode_link(FEED, OLD_GUID))
    assert meta.aliases == (("apple_podcasts", OLD_EPISODE),)
    assert meta.thumbnail_url == "https://is1-ssl.mzstatic.com/old/600x600bb.jpg"
    assert stub.seen[1] == f"podcasts.apple.com/podcast/id{SHOW}?i={OLD_EPISODE}"


async def test_guid_not_in_the_feed_is_its_bare_audio_link():
    stub = Apple(feed=feed_xml("something-else"))
    meta = await resolve(LINK, stub)
    assert meta.stored_as == REG.match(AUDIO)
    assert meta.stored_as.platform == "podcast"
    assert meta.aliases == (("apple_podcasts", EPISODE),)
    # Stored as a pasted audio link is: the file may be another show's, and items
    # are shared, so nothing Apple or the feed says about it is written.
    assert meta == ItemMetadata(
        aliases=(("apple_podcasts", EPISODE),), stored_as=meta.stored_as
    )


@pytest.mark.parametrize(
    "audio",
    [
        "https://cdn.example.com/stream?id=1",  # no audio extension
        "https://feeds.evil.example/x.xml#guid=someone-elses",  # not an audio file
    ],
)
async def test_guid_not_in_the_feed_and_no_audio_file(audio):
    data = lookup_json()
    data["results"][1]["episodeUrl"] = audio
    stub = Apple(lookup=data, feed=feed_xml("something-else"))
    with pytest.raises(ResolveError, match="no longer in its show's feed"):
        await resolve(LINK, stub)
    assert NOT_IN_FEED.startswith("This episode is no longer")


@pytest.mark.parametrize(
    "feed",
    [
        b"<html>not a feed</html>",  # a CDN's error page served as 200
        httpx.Response(404),
        httpx.Response(503),
    ],
)
async def test_an_unreadable_feed_stores_nothing(feed):
    """Only a feed that was read and lacks the guid falls back: otherwise the Apple
    id would be tied to the audio item for good, and a feed pick would be another item."""
    with pytest.raises(ResolveError, match="feed could not be read"):
        await resolve(LINK, Apple(feed=feed))


async def test_a_slow_feed_stores_nothing(monkeypatch):
    monkeypatch.setattr(apple_mod, "DEADLINE", 0.05)

    async def handler(request):
        if request.headers["host"] == "feeds.example.com":
            await asyncio.sleep(1)
        return Apple()(request)

    m = REG.match(LINK)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ResolveError, match="feed took too long"):
            await REG.resolve(m, http)


async def test_the_feeds_own_cover_comes_first(monkeypatch):
    feeds = PodcastFeedProvider(public)
    plain = feeds.metadata
    monkeypatch.setattr(
        feeds,
        "metadata",
        lambda f, e: ItemMetadata(
            **{**vars(plain(f, e)), "thumbnail_url": "https://example.com/cover.jpg"}
        ),
    )
    apple = ApplePodcastsProvider(feeds)
    m = REG.match(LINK)
    async with httpx.AsyncClient(transport=httpx.MockTransport(Apple())) as http:
        meta = await apple.resolve(m, http)
    assert meta.thumbnail_url == "https://example.com/cover.jpg"


async def test_lookup_knows_the_feed_when_the_page_does_not():
    """An old episode whose page names no feed still uses the feed the lookup lists."""
    stub = Apple(page=page_html(feed=None))
    link = f"https://podcasts.apple.com/podcast/id{SHOW}?i={OLD_EPISODE}"
    meta = await resolve(link, stub)
    assert meta.stored_as == REG.match(episode_link(FEED, OLD_GUID))


async def test_no_feed_is_refused():
    stub = Apple(lookup=lookup_json(feed=None), page=page_html(EPISODE, feed=None))
    with pytest.raises(ResolveError, match="only available inside Apple Podcasts"):
        await resolve(LINK, stub)
    assert not any(s.startswith("feeds.") for s in stub.seen)


async def test_unknown_episode_is_not_found():
    # The page of an unknown episode redirects to the show's page.
    stub = Apple(lookup=lookup_json(episodes=()))
    with pytest.raises(ItemNotFound):
        await resolve(LINK, stub)
    assert stub.seen[-1] == f"podcasts.apple.com/us/podcast/x/id{SHOW}"


def _timeout(request):
    raise httpx.ConnectTimeout("slow")


@pytest.mark.parametrize(
    "lookup",
    [httpx.Response(503), httpx.Response(200, content=b"<html>")],
)
async def test_apple_answers_badly(lookup):
    with pytest.raises(ResolveError, match="Apple Podcasts"):
        await resolve(LINK, Apple(lookup=lookup))


async def test_apple_unreachable():
    m = REG.match(LINK)
    async with httpx.AsyncClient(transport=httpx.MockTransport(_timeout)) as http:
        with pytest.raises(ResolveError, match="could not be asked"):
            await REG.resolve(m, http)


async def test_apple_slow(monkeypatch):
    monkeypatch.setattr(apple_mod, "DEADLINE", 0.05)

    async def slow(request):
        await asyncio.sleep(1)
        return httpx.Response(200, json=lookup_json())

    m = REG.match(LINK)
    async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as http:
        with pytest.raises(ResolveError, match="too long"):
            await REG.resolve(m, http)


async def test_show_feed_for_the_picker():
    apple = REG.provider("apple_podcasts")
    assert isinstance(apple, ApplePodcastsProvider)
    show = apple.show_of(urlsplit(f"https://podcasts.apple.com/gb/podcast/x/id{SHOW}"))
    assert show == (SHOW, "gb")
    stub = Apple()
    async with httpx.AsyncClient(transport=httpx.MockTransport(stub)) as http:
        assert await apple.show_feed(*show, http) == FEED
        stub.lookup = lookup_json(feed=None)
        with pytest.raises(ResolveError, match="only available inside Apple"):
            await apple.show_feed(*show, http)
        stub.lookup = {"resultCount": 0, "results": []}
        with pytest.raises(ItemNotFound):
            await apple.show_feed(*show, http)


# ------------------------------------------------------------------ parsing


def test_lookup_ignores_other_shows_and_bad_fields():
    data = lookup_json()
    data["results"][1] |= {
        "trackTimeMillis": "long",
        "releaseDate": "yesterday",
        "episodeUrl": "javascript:alert(1)",
    }
    data["results"].append({**data["results"][1], "collectionId": 1, "trackId": 9})
    ep = episode_from_lookup(data, SHOW, EPISODE)
    assert ep is not None
    assert ep.duration_seconds is None and ep.published_at is None
    assert ep.audio_url is None and ep.guid == GUID
    # Not in the lookup: only the show's row, for its feed.
    assert episode_from_lookup(data, SHOW, "9") == AppleEpisode(
        feed_url=FEED, show="The Example Show", artwork=SHOW_ART
    )
    assert episode_from_lookup({"results": []}, SHOW, "9") is None
    assert episode_from_lookup({"results": "x"}, SHOW, EPISODE) is None


def test_page_names_the_episodes_own_show():
    """A link with the wrong show id still finds the episode's feed, as Apple does."""
    ep = episode_from_page(page_html(), "42", OLD_EPISODE)
    assert ep is not None and ep.feed_url == FEED and ep.guid == OLD_GUID


def test_page_without_the_block_or_the_episode():
    assert episode_from_page(b"<html></html>", SHOW, OLD_EPISODE) is None
    assert episode_from_page(page_html(), SHOW, "123") is None
    broken = b'<script type="application/json" id="serialized-server-data">{</script>'
    assert episode_from_page(broken, SHOW, OLD_EPISODE) is None
    deep = (
        b'<script type="application/json" id="serialized-server-data">'
        + b"[" * 100_000
        + b"]" * 100_000
        + b"</script>"
    )
    assert episode_from_page(deep, SHOW, OLD_EPISODE) is None
    assert APPLE_ONLY.endswith("inside Apple Podcasts.")
