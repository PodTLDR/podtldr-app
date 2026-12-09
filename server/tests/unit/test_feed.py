"""Podcast feeds: link matching, feed parsing, resolving, and the guarded fetch."""

from __future__ import annotations

import ipaddress

import httpx
import pytest

from summarizer_mcp.models import thumbnail_url
from summarizer_mcp.resolver import ItemNotFound, ResolveError, default_registry
from summarizer_mcp.resolver.feed import (
    FeedError,
    PodcastFeedProvider,
    episode_link,
    parse_date,
    parse_duration,
    parse_feed,
    split_episode_link,
)
from summarizer_mcp.resolver.netguard import (
    BlockedURL,
    FetchFailed,
    is_public,
    safe_fetch,
)

PUBLIC_IP = "93.184.215.14"
FEED = "https://feeds.example.com/show.xml"


async def public(host: str, port: int) -> list[str]:
    return [PUBLIC_IP]


async def private(host: str, port: int) -> list[str]:
    return ["10.0.0.7"]


REG = default_registry(public)

FEED_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0">
<channel>
  <title>The  Example
  Show</title>
  <link>https://example.com/show</link>
  <language>en_US</language>
  <itunes:author>Ann Host</itunes:author>
  <itunes:category text="Technology"><itunes:category text="Podcasting"/></itunes:category>
  <item>
    <title>Older episode</title>
    <guid isPermaLink="false">ep-1</guid>
    <pubDate>Mon, 01 Dec 2025 10:00:00 GMT</pubDate>
    <itunes:duration>3723</itunes:duration>
    <enclosure url="https://cdn.example.com/ep1.mp3" length="1" type="audio/mpeg"/>
  </item>
  <item>
    <title>Newest: with a transcript</title>
    <guid>tag:example.com,2025:ep/2</guid>
    <pubDate>Tue, 02 Dec 2025 08:30:00 +0100</pubDate>
    <link>https://example.com/ep2</link>
    <itunes:duration>1:02:03</itunes:duration>
    <enclosure url="https://cdn.example.com/ep2.mp3?src=rss" length="1" type="audio/mpeg"/>
    <podcast:transcript url="https://example.com/ep2.vtt" type="text/vtt" language="en"/>
  </item>
  <item>
    <title>No guid</title>
    <enclosure url="http://plain.example.com/ep3.m4a" type="audio/x-m4a"/>
  </item>
  <item><title>Neither guid nor audio</title></item>
</channel>
</rss>"""


# ------------------------------------------------------------------ matching


def test_episode_link_round_trip():
    link = episode_link(FEED, "tag:example.com,2025:ep/2")
    assert link == FEED + "#guid=tag:example.com,2025:ep/2"
    assert split_episode_link(link) == (FEED, "tag:example.com,2025:ep/2")
    assert split_episode_link("https://cdn.example.com/a.mp3") is None
    odd = episode_link(FEED, "a b#c%d")
    assert split_episode_link(odd) == (FEED, "a b#c%d")


@pytest.mark.parametrize(
    "link, pid, canon",
    [
        (FEED + "#guid=ep-1", FEED + "#guid=ep-1", FEED + "#guid=ep-1"),
        (
            "HTTPS://Feeds.Example.COM:443/show.xml#guid=ep-1",
            FEED + "#guid=ep-1",
            FEED + "#guid=ep-1",
        ),
        (
            "http://feeds.example.com:80/show.xml?x=1#guid=ep%201",
            "http://feeds.example.com/show.xml?x=1#guid=ep%201",
            "https://feeds.example.com/show.xml?x=1#guid=ep%201",
        ),
        (
            "https://cdn.example.com/path/ep1.MP3?token=abc#t=30",
            "https://cdn.example.com/path/ep1.MP3?token=abc",
            "https://cdn.example.com/path/ep1.MP3?token=abc",
        ),
        (
            "http://cdn.example.com/ep.m4a",
            "http://cdn.example.com/ep.m4a",
            "https://cdn.example.com/ep.m4a",
        ),
    ],
)
def test_podcast_links_match(link, pid, canon):
    m = REG.match(link)
    assert m is not None, link
    assert (m.platform, m.platform_id, m.canonical_url, m.media_type) == (
        "podcast",
        pid,
        canon,
        "audio",
    )


@pytest.mark.parametrize(
    "link",
    [
        FEED,  # a feed alone is not an episode
        FEED + "#guid=",
        FEED + "#guid=" + "x" * 400,
        FEED + "#guid=a%0Ab",
        "https://example.com/" + "a" * 600 + ".mp3",
        "ftp://cdn.example.com/ep.mp3",
        "https://cdn.example.com/ep.mp3.html",
        "https://user:pw@cdn.example.com/ep.mp3",
    ],
)
def test_podcast_links_rejected(link):
    assert REG.match(link) is None, link


def test_youtube_still_wins():
    m = REG.match("https://www.youtube.com/watch?v=dQw4w9WgXcQ#guid=x")
    assert m is not None and m.platform == "youtube"


# ------------------------------------------------------------------ parsing


def test_parse_feed():
    feed = parse_feed(FEED_XML, FEED)
    assert feed.title == "The Example Show"
    assert feed.author == "Ann Host"
    assert feed.link == "https://example.com/show"
    assert feed.language == "en-US"
    assert feed.category == "Technology"
    assert [e.guid for e in feed.episodes] == [
        "ep-1",
        "tag:example.com,2025:ep/2",
        "http://plain.example.com/ep3.m4a",  # no guid: the audio link stands in
    ]
    one, two, three = feed.episodes
    assert one.duration_seconds == 3723 and one.transcripts == ()
    assert one.published_at == "2025-12-01T10:00:00+00:00"
    assert two.duration_seconds == 3723 and two.link == "https://example.com/ep2"
    assert two.published_at == "2025-12-02T08:30:00+01:00"
    assert two.audio_url == "https://cdn.example.com/ep2.mp3?src=rss"
    assert [(t.url, t.type, t.language) for t in two.transcripts] == [
        ("https://example.com/ep2.vtt", "text/vtt", "en")
    ]
    assert three.title == "No guid" and three.audio_type == "audio/x-m4a"


@pytest.mark.parametrize(
    "data",
    [
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><rss><channel><title>&b;</title></channel></rss>',
        b"<feed xmlns='http://www.w3.org/2005/Atom'><title>x</title></feed>",
        b"<html><body>Not a feed</body></html>",
        b"<rss><channel><title>cut off",
        b"",
    ],
)
def test_parse_feed_refuses(data):
    with pytest.raises(FeedError):
        parse_feed(data, FEED)


def test_parse_feed_large_feed_keeps_only_what_it_needs():
    items = b"".join(
        b"<item><title>E%d</title><guid>g%d</guid><description>%s</description></item>"
        % (i, i, b"x" * 2000)
        for i in range(2000)
    )
    feed = parse_feed(
        b"<rss><channel><title>Big</title>" + items + b"</channel></rss>", FEED
    )
    assert len(feed.episodes) == 2000 and feed.episodes[-1].guid == "g1999"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("3723", 3723),
        ("3723.9", 3723),
        ("1:02:03", 3723),
        ("62:03", 3723),
        ("0", None),
        ("", None),
        ("abc", None),
        ("1:2:3:4", None),
        (None, None),
    ],
)
def test_parse_duration(value, expected):
    assert parse_duration(value) == expected


def test_parse_date():
    assert parse_date("Wed, 03 Dec 2025 07:00:00 -0500") == "2025-12-03T07:00:00-05:00"
    assert parse_date("03 Dec 2025 07:00:00") == "2025-12-03T07:00:00+00:00"
    assert parse_date("yesterday") is None and parse_date(None) is None


def _cover_feed(channel: str, item: str) -> bytes:
    return (
        '<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
        f"<title>Show</title>{channel}<item><guid>g</guid>{item}</item></channel></rss>"
    ).encode()


SHOW_ITUNES = '<itunes:image href="https://img.example.com/show.jpg"/>'
SHOW_RSS = (
    "<image><url>https://img.example.com/rss.png</url><title>Show</title></image>"
)
EP_ITUNES = '<itunes:image href="https://img.example.com/ep.jpg"/>'


@pytest.mark.parametrize(
    "channel, item, cover",
    [
        # the episode's own image first
        (SHOW_ITUNES + SHOW_RSS, EP_ITUNES, "https://img.example.com/ep.jpg"),
        # else the show's <itunes:image>, then its <image><url>
        (SHOW_RSS + SHOW_ITUNES, "", "https://img.example.com/show.jpg"),
        (SHOW_RSS, "", "https://img.example.com/rss.png"),
        # an episode's plain <image> is not its cover; a blank href is no image
        (
            SHOW_RSS,
            "<image><url>https://img.example.com/x.png</url></image>",
            "https://img.example.com/rss.png",
        ),
        (
            '<itunes:image href="  "/>' + SHOW_RSS,
            '<itunes:image href=""/>',
            "https://img.example.com/rss.png",
        ),
        # no image at all
        ("", "", None),
        ("<image><title>No url</title></image>", "", None),
    ],
)
def test_cover_image(channel, item, cover):
    feed = parse_feed(_cover_feed(channel, item), FEED)
    meta = PodcastFeedProvider().metadata(feed, feed.episodes[0])
    assert meta.thumbnail_url == cover
    assert thumbnail_url(meta.thumbnail_url) == cover


HTTP_ITUNES = '<itunes:image href="http://img.example.com/plain.jpg"/>'


@pytest.mark.parametrize(
    "channel, item, cover",
    [
        # an http: episode image gives way to the show's https one
        (SHOW_ITUNES, HTTP_ITUNES, "https://img.example.com/show.jpg"),
        # an http: show <itunes:image> gives way to its https <image><url>
        (HTTP_ITUNES + SHOW_RSS, "", "https://img.example.com/rss.png"),
        (HTTP_ITUNES + SHOW_RSS, HTTP_ITUNES, "https://img.example.com/rss.png"),
        # only http: images: none, and none is upgraded
        (HTTP_ITUNES, HTTP_ITUNES, None),
        ("<image><url>http://img.example.com/rss.png</url></image>", "", None),
    ],
)
def test_http_cover_image_is_skipped_not_upgraded(channel, item, cover):
    feed = parse_feed(_cover_feed(channel, item), FEED)
    meta = PodcastFeedProvider().metadata(feed, feed.episodes[0])
    assert meta.thumbnail_url == cover


def test_show_without_cover_episodes_with_and_without():
    data = (
        b'<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
        b"<title>Show</title>"
        b"<item><guid>a</guid>" + EP_ITUNES.encode() + b"</item>"
        b"<item><guid>b</guid></item></channel></rss>"
    )
    feed = parse_feed(data, FEED)
    assert feed.image is None
    a, b = feed.episodes
    assert feed.cover(a) == "https://img.example.com/ep.jpg"
    assert feed.cover(b) is None


# ------------------------------------------------------------------ resolving


def _http(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def feed_host(request: httpx.Request) -> httpx.Response:
    assert request.url.host == PUBLIC_IP  # pinned to the checked address
    assert request.headers["host"] == "feeds.example.com"
    assert request.extensions.get("sni_hostname") == "feeds.example.com"
    if request.url.path == "/show.xml":
        return httpx.Response(200, content=FEED_XML)
    return httpx.Response(404)


async def test_resolve_episode_from_feed():
    m = REG.match(episode_link(FEED, "tag:example.com,2025:ep/2"))
    async with _http(feed_host) as http:
        meta = await REG.resolve(m, http)
    assert meta.title == "Newest: with a transcript"
    assert meta.creator == "The Example Show"
    assert meta.duration_seconds == 3723 and meta.language == "en-US"
    assert meta.creator_id == FEED and meta.creator_url == "https://example.com/show"
    assert meta.published_at == "2025-12-02T08:30:00+01:00"
    assert meta.source_category == "Technology"
    # The feed's enclosure is not trusted as an alias (it may name another show's file).
    assert meta.aliases == ()
    assert meta.canonical_url == "https://cdn.example.com/ep2.mp3?src=rss"
    assert meta.thumbnail_url is None  # this feed has no image


async def test_resolve_http_audio_falls_back_to_an_https_link():
    feed = parse_feed(FEED_XML, FEED)
    meta = PodcastFeedProvider().metadata(feed, feed.episodes[2])
    assert meta.canonical_url == "https://example.com/show"
    assert meta.aliases == ()


async def test_resolve_missing_episode_and_missing_feed():
    async with _http(feed_host) as http:
        with pytest.raises(ItemNotFound):
            await REG.resolve(REG.match(FEED + "#guid=nope"), http)
        with pytest.raises(ItemNotFound):
            await REG.resolve(
                REG.match("https://feeds.example.com/gone.xml#guid=x"), http
            )


async def test_resolve_feed_temporary_failures():
    for handler in (lambda r: httpx.Response(503), _raise_timeout):
        async with _http(handler) as http:
            with pytest.raises(ResolveError):
                await REG.resolve(REG.match(FEED + "#guid=ep-1"), http)


def _raise_timeout(request):
    raise httpx.ConnectTimeout("slow")


async def test_resolve_feed_on_a_private_host_is_not_found():
    reg = default_registry(private)
    async with _http(feed_host) as http:
        with pytest.raises(ItemNotFound, match="not public"):
            await reg.resolve(reg.match(FEED + "#guid=ep-1"), http)


async def test_resolve_audio_link_asks_for_headers_only():
    seen = []

    def handler(request):
        seen.append(request.method)
        if request.headers["host"] == "gone.example.com":
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "audio/mpeg"})

    async with _http(handler) as http:
        meta = await REG.resolve(REG.match("https://cdn.example.com/a.mp3"), http)
        assert meta.title is None and meta.canonical_url is None
        with pytest.raises(ItemNotFound):
            await REG.resolve(REG.match("https://gone.example.com/a.mp3"), http)
    assert seen == ["HEAD", "HEAD"]


# ------------------------------------------------------------------ the guarded fetch


@pytest.mark.parametrize(
    "address, ok",
    [
        ("93.184.215.14", True),
        ("2606:2800:220:1:248:1893:25c8:1946", True),
        ("127.0.0.1", False),
        ("10.1.2.3", False),
        ("172.16.0.1", False),
        ("192.168.1.1", False),
        ("169.254.169.254", False),  # cloud metadata
        ("100.64.0.1", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fe80::1", False),
        ("fd00::1", False),
        ("::ffff:127.0.0.1", False),
        ("::ffff:93.184.215.14", True),
        ("64:ff9b::a00:1", False),
        ("2002:a00:1::", False),
    ],
)
def test_is_public(address, ok):
    assert is_public(ipaddress.ip_address(address)) is ok


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "gopher://example.com/",
        "https://user:pw@example.com/feed",
        "http://localhost/feed",
        "http://127.0.0.1/feed",
        "http://[::1]/feed",
        "http://169.254.169.254/latest/meta-data/",
    ],
)
async def test_blocked_urls(url):
    async with _http(lambda r: httpx.Response(200)) as http:
        with pytest.raises(BlockedURL):
            await safe_fetch(http, url, max_bytes=100, resolve=public)


async def test_a_host_with_any_private_address_is_blocked():
    async def mixed(host, port):
        return [PUBLIC_IP, "192.168.0.2"]

    async with _http(lambda r: httpx.Response(200)) as http:
        with pytest.raises(BlockedURL):
            await safe_fetch(http, FEED, max_bytes=100, resolve=mixed)


async def test_redirects_are_checked_at_every_hop():
    async def by_host(host, port):
        return ["127.0.0.1"] if host == "internal.example.com" else [PUBLIC_IP]

    def handler(request):
        if request.headers["host"] == "feeds.example.com":
            return httpx.Response(
                302, headers={"location": "http://internal.example.com/admin"}
            )
        return httpx.Response(200, content=b"secret")

    async with _http(handler) as http:
        with pytest.raises(BlockedURL):
            await safe_fetch(http, FEED, max_bytes=100, resolve=by_host)


async def test_redirects_are_followed_and_capped():
    def hop(request):
        n = int(request.url.params.get("n", "0"))
        return httpx.Response(302, headers={"location": f"/show.xml?n={n + 1}"})

    async with _http(hop) as http:
        with pytest.raises(FetchFailed, match="redirects"):
            await safe_fetch(http, FEED, max_bytes=100, resolve=public)

    def once(request):
        if "moved" in request.url.path:
            return httpx.Response(200, content=b"ok")
        return httpx.Response(
            301, headers={"location": "https://other.example.com/moved"}
        )

    async with _http(once) as http:
        got = await safe_fetch(http, FEED, max_bytes=100, resolve=public)
    assert got.body == b"ok" and got.url == "https://other.example.com/moved"


async def test_size_cap():
    async with _http(lambda r: httpx.Response(200, content=b"x" * 101)) as http:
        with pytest.raises(FetchFailed, match="too large"):
            await safe_fetch(http, FEED, max_bytes=100, resolve=public)
    async with _http(
        lambda r: httpx.Response(200, headers={"content-length": "999999"})
    ) as http:
        with pytest.raises(FetchFailed, match="too large"):
            await safe_fetch(http, FEED, max_bytes=100, resolve=public)


async def test_deadline():
    import asyncio

    async def slow(host, port):
        await asyncio.sleep(1)
        return [PUBLIC_IP]

    async with _http(lambda r: httpx.Response(200)) as http:
        with pytest.raises(FetchFailed, match="too long"):
            await safe_fetch(http, FEED, max_bytes=100, resolve=slow, deadline=0.05)
