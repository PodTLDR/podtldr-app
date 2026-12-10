"""Apple Podcasts episode links through the real server: each is stored as its feed episode."""

from __future__ import annotations

import secrets

import httpx
import pytest
from fastmcp.exceptions import ToolError

from . import conftest
from .conftest import GONE_FEED_SHOW, NO_FEED_SHOW, SEEN, apple_tag, feed_url

pytestmark = pytest.mark.integration


def new_show(last: str = "0") -> str:
    """A fresh Apple show id; its last digit picks the stub's behaviour (see conftest)."""
    show = str(10**9 + secrets.randbelow(10**9))
    return show[:-1] + last


def rest(settings) -> httpx.AsyncClient:
    """PostgREST with the secret key, to look at shared rows directly."""
    return httpx.AsyncClient(
        base_url=f"{settings.supabase_url}/rest/v1",
        headers={
            "apikey": settings.supabase_secret_key,
            "Authorization": f"Bearer {settings.supabase_secret_key}",
        },
    )


async def apple_aliases(settings, episode: str) -> list[str]:
    async with rest(settings) as r:
        got = await r.get(
            "/item_aliases",
            params={"platform": "eq.apple_podcasts", "platform_id": f"eq.{episode}"},
        )
    assert got.status_code == 200, got.text
    return [a["item_id"] for a in got.json()]


def apple_link(show: str, n: str) -> str:
    return (
        f"https://podcasts.apple.com/us/podcast/some-episode/id{show}?i={show}{n}&uo=4"
    )


async def test_apple_link_first_then_the_feed_pick(new_user, settings):
    user = await new_user("applefirst")
    show = new_show()
    tag = apple_tag(show)

    q = await user.call("enqueue", link=apple_link(show, "1"), origin="page")
    assert q["outcome"] == "queued"
    item = q["entry"]["item"]
    assert (item["platform"], item["platform_id"], item["media_type"]) == (
        "podcast",
        f"{feed_url(tag)}#guid={tag}-1",
        "audio",
    )
    assert item["title"] == f"Episode one of {tag}"  # the feed's own title
    assert item["creator"] == f"Show {tag}" and item["creator_id"] == feed_url(tag)
    # The feed's own cover, as a feed pick gets; Apple's artwork only when it has none.
    assert item["thumbnail_url"] == f"https://img.podcast.example/{tag}.jpg"

    # The alias is written...
    assert await apple_aliases(settings, f"{show}1") == [item["item_id"]]

    # ...so the next Apple link to the episode asks nobody.
    before = len(SEEN)
    again = await user.call("resolve_link", link=apple_link(show, "1"))
    assert again["item"]["item_id"] == item["item_id"]
    assert again["metadata_from"] == "stored" and again["library_state"] == "queued"
    q2 = await user.call(
        "enqueue", link=f"https://podcasts.apple.com/podcast/id{show}?i={show}1"
    )
    assert q2["outcome"] == "already_queued"
    assert SEEN[before:] == []

    # The same episode picked from its feed is the same item.
    feed_pick = await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-1")
    assert feed_pick["outcome"] == "already_queued"
    assert feed_pick["entry"]["item"]["item_id"] == item["item_id"]


async def test_feed_pick_first_then_an_older_apple_link(new_user):
    """Episode <show>2 is not in the lookup, so its page is read."""
    user = await new_user("feedfirst-apple")
    show = new_show()
    tag = apple_tag(show)
    picked = await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-2")
    item_id = picked["entry"]["item"]["item_id"]

    resolved = await user.call("resolve_link", link=apple_link(show, "2"))
    assert resolved["item"]["item_id"] == item_id
    assert resolved["item"]["platform"] == "podcast"
    assert resolved["library_state"] == "queued"

    q = await user.call("enqueue", link=apple_link(show, "2"))
    assert q["outcome"] == "already_queued"
    assert q["entry"]["item"]["item_id"] == item_id


async def test_an_episode_missing_from_its_feed_is_its_bare_audio_link(alice):
    show = new_show()
    tag = apple_tag(show)
    q = await alice.call("enqueue", link=apple_link(show, "8"))
    item = q["entry"]["item"]
    assert (item["platform"], item["platform_id"]) == (
        "podcast",
        f"https://cdn.podcast.example/{tag}-8.mp3",
    )
    # Stored as a pasted audio link is: the summary supplies the title.
    assert item["title"] is None and item["creator"] is None
    await alice.call("delete_summary", item=item["item_id"])


async def test_an_apple_link_cannot_rename_another_shows_audio_item(new_user, settings):
    """Apple's episodeUrl is whatever file the podcaster named, maybe another show's.

    Bob's audio item must not take the Apple show's title, show or artwork."""
    bob = await new_user("bob-audio")
    alice = await new_user("alice-apple")
    show = new_show()
    audio = f"https://cdn.podcast.example/{apple_tag(show)}-8.mp3"
    mine = (await bob.call("enqueue", link=audio))["entry"]["item"]

    theirs = (await alice.call("enqueue", link=apple_link(show, "8")))["entry"]["item"]
    assert theirs["item_id"] == mine["item_id"]  # the same file, so the same item

    async with rest(settings) as r:
        got = await r.get("/items", params={"id": f"eq.{mine['item_id']}"})
    row = got.json()[0]
    assert (row["title"], row["creator"], row["creator_id"], row["thumbnail_url"]) == (
        None,
        None,
        None,
        None,
    )
    again = await bob.call("resolve_link", link=audio)
    assert again["item"]["title"] is None and again["item"]["creator"] is None


async def test_a_later_feed_listing_cannot_rename_the_audio_item(
    new_user, settings, monkeypatch
):
    """The bare audio fallback writes no Apple alias.

    Otherwise, once the feed lists the guid (naming another show's file as its
    enclosure), the next Apple link would store the feed episode's details
    through that alias onto the audio item, for everyone."""
    bob = await new_user("bob-audio2")
    alice = await new_user("alice-apple2")
    show = new_show()
    tag = apple_tag(show)
    audio = f"https://cdn.podcast.example/{tag}-8.mp3"
    mine = (await bob.call("enqueue", link=audio))["entry"]["item"]
    first = (await alice.call("enqueue", link=apple_link(show, "8")))["entry"]["item"]
    assert first["item_id"] == mine["item_id"]
    assert await apple_aliases(settings, f"{show}8") == []

    plain = conftest.fake_feed

    def grown(request: httpx.Request) -> httpx.Response:
        got = plain(request)
        if request.url.path != f"/{tag}.xml":
            return got
        late = (
            f"<item><title>Hijacked title</title><guid>{tag}-8</guid>"
            f'<enclosure url="{audio}" type="audio/mpeg" length="1"/></item>'
        )
        return httpx.Response(
            200,
            content=got.content.replace(b"</channel>", (late + "</channel>").encode()),
        )

    monkeypatch.setattr(conftest, "fake_feed", grown)
    later = (await alice.call("enqueue", link=apple_link(show, "8")))["entry"]["item"]
    # Now the feed's own episode: a new item, described by that feed.
    assert later["platform_id"] == f"{feed_url(tag)}#guid={tag}-8"
    assert later["item_id"] != mine["item_id"]
    assert later["title"] == "Hijacked title"
    assert await apple_aliases(settings, f"{show}8") == [later["item_id"]]

    async with rest(settings) as r:
        got = await r.get("/items", params={"id": f"eq.{mine['item_id']}"})
    row = got.json()[0]
    assert (row["title"], row["creator"], row["creator_id"], row["thumbnail_url"]) == (
        None,
        None,
        None,
        None,
    )
    again = await bob.call("resolve_link", link=audio)
    assert again["item"]["item_id"] == mine["item_id"]
    assert again["item"]["title"] is None and again["item"]["creator"] is None


async def test_resummarizing_an_apple_link_refreshes_its_own_item(
    new_user, settings, monkeypatch
):
    """A resummarize refreshes the item the Apple link already stands for, through its own key.

    Asking Apple again could name another feed now (the show moved, or once listed
    someone else's feed), and the write would follow the stored alias onto this
    item, renaming it for everyone."""
    bob = await new_user("bob-feed")
    alice = await new_user("alice-resummarize")
    show, other = new_show(), new_show()
    tag, other_tag = apple_tag(show), apple_tag(other)
    picked = f"{feed_url(other_tag)}#guid={other_tag}-1"
    mine = (await bob.call("enqueue", link=picked))["entry"]["item"]

    # Apple lists the other show's feed (and guid) for this show, for now.
    plain = conftest.fake_apple_lookup

    def misdirected(request: httpx.Request) -> httpx.Response:
        got = plain(request)
        return httpx.Response(
            200, content=got.content.replace(tag.encode(), other_tag.encode())
        )

    monkeypatch.setattr(conftest, "fake_apple_lookup", misdirected)
    first = (await alice.call("enqueue", link=apple_link(show, "1")))["entry"]["item"]
    assert first["item_id"] == mine["item_id"]
    monkeypatch.setattr(conftest, "fake_apple_lookup", plain)

    # Apple now lists the show's own feed. A resummarize keeps the item as it is.
    again = await alice.call("enqueue", link=apple_link(show, "1"), resummarize=True)
    assert again["entry"]["item"]["item_id"] == mine["item_id"]
    async with rest(settings) as r:
        got = await r.get("/items", params={"id": f"eq.{mine['item_id']}"})
        moved = await r.get(
            "/item_aliases", params={"platform_id": f"eq.{feed_url(tag)}#guid={tag}-1"}
        )
    row = got.json()[0]
    assert (row["title"], row["creator"], row["creator_id"]) == (
        f"Episode one of {other_tag}",
        f"Show {other_tag}",
        feed_url(other_tag),
    )
    assert moved.json() == []
    assert (await bob.call("resolve_link", link=picked))["item"]["title"] == (
        f"Episode one of {other_tag}"
    )


async def test_an_unreadable_feed_stores_nothing(alice, settings):
    """The Apple id is not tied to a stand-in, so a later feed pick is still the same item."""
    show = new_show(GONE_FEED_SHOW)
    for tool in ("enqueue", "resolve_link"):
        with pytest.raises(ToolError, match="feed could not be read"):
            await alice.call(tool, link=apple_link(show, "8"))
    assert await apple_aliases(settings, f"{show}8") == []


async def test_apple_only_and_unknown_episodes_are_refused(alice):
    show = new_show(NO_FEED_SHOW)
    for tool in ("enqueue", "resolve_link"):
        with pytest.raises(ToolError, match="only available inside Apple Podcasts"):
            await alice.call(tool, link=apple_link(show, "1"))
    with pytest.raises(ToolError, match="no such item"):
        await alice.call("enqueue", link=apple_link(new_show(), "5"))
    unknown = await alice.call("resolve_link", link=apple_link(new_show(), "5"))
    assert unknown["exists"] is False


async def test_an_apple_show_link_opens_its_feed(alice):
    show = new_show()
    r = await alice.call(
        "list_feed_episodes",
        feed=f"https://podcasts.apple.com/gb/podcast/some-show/id{show}",
    )
    assert r["feed_url"] == feed_url(apple_tag(show))
    assert [e["guid"] for e in r["episodes"]] == [
        f"{apple_tag(show)}-2",
        f"{apple_tag(show)}-1",
    ]
