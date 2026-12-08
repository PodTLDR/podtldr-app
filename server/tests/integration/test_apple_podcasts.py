"""Apple Podcasts episode links through the real server: each is stored as its feed episode."""

from __future__ import annotations

import secrets

import httpx
import pytest
from fastmcp.exceptions import ToolError

from .conftest import NO_FEED_SHOW, SEEN, apple_tag, feed_url

pytestmark = pytest.mark.integration


def new_show(no_feed: bool = False) -> str:
    show = str(10**9 + secrets.randbelow(10**9))
    return show[:-1] + (NO_FEED_SHOW if no_feed else "0")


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
    assert item["thumbnail_url"] == f"https://is1-ssl.mzstatic.com/{tag}/600x600bb.jpg"

    # The alias is written...
    async with httpx.AsyncClient(
        base_url=f"{settings.supabase_url}/rest/v1",
        headers={
            "apikey": settings.supabase_secret_key,
            "Authorization": f"Bearer {settings.supabase_secret_key}",
        },
    ) as rest:
        r = await rest.get(
            "/item_aliases",
            params={"platform": "eq.apple_podcasts", "platform_id": f"eq.{show}1"},
        )
        assert r.status_code == 200, r.text
        assert [a["item_id"] for a in r.json()] == [item["item_id"]]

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


async def test_an_episode_missing_from_its_feed_is_its_audio_link(alice):
    show = new_show()
    tag = apple_tag(show)
    q = await alice.call("enqueue", link=apple_link(show, "8"))
    item = q["entry"]["item"]
    assert (item["platform"], item["platform_id"]) == (
        "podcast",
        f"https://cdn.podcast.example/{tag}-8.mp3",
    )
    assert item["title"] == f"Apple title of {tag}-8"
    assert item["duration_seconds"] == 600
    await alice.call("delete_summary", item=item["item_id"])


async def test_apple_only_and_unknown_episodes_are_refused(alice):
    show = new_show(no_feed=True)
    with pytest.raises(ToolError, match="only available inside Apple Podcasts"):
        await alice.call("enqueue", link=apple_link(show, "1"))
    with pytest.raises(ToolError, match="no such item"):
        await alice.call("enqueue", link=apple_link(new_show(), "5"))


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
