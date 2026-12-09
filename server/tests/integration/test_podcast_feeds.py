"""Podcast feed episodes through the real server: pick from a feed, queue, claim, save."""

from __future__ import annotations

import secrets

import pytest
from fastmcp.exceptions import ToolError

from .conftest import FEED_HOST, PRIVATE_HOST, SUMMARY, feed_url

pytestmark = pytest.mark.integration


@pytest.fixture
def tag() -> str:
    return "show" + secrets.token_hex(4)


async def test_list_feed_episodes_gives_links_newest_first(alice, tag):
    shouted = feed_url(tag).replace(FEED_HOST, FEED_HOST.upper())
    r = await alice.call("list_feed_episodes", feed=shouted)
    assert r["feed_url"] == feed_url(tag)
    assert (r["title"], r["language"], r["total"]) == (f"Show {tag}", "en", 2)
    assert r["show_url"] == f"https://show.podcast.example/{tag}"
    assert r["thumbnail_url"] == f"https://img.podcast.example/{tag}.jpg"
    newest, older = r["episodes"]
    assert newest["link"] == f"{feed_url(tag)}#guid={tag}-2"
    assert newest["has_transcript"] is True and older["has_transcript"] is False
    assert older["duration_seconds"] == 2700
    assert older["audio_url"] == f"https://cdn.podcast.example/{tag}-1.mp3"
    assert newest["thumbnail_url"] == f"https://img.podcast.example/{tag}-2.jpg"
    assert older["thumbnail_url"] == f"https://img.podcast.example/{tag}.jpg"
    one = await alice.call("list_feed_episodes", feed=feed_url(tag), limit=1)
    assert len(one["episodes"]) == 1 and one["total"] == 2


@pytest.mark.parametrize(
    "feed, message",
    [
        (f"https://{FEED_HOST}/missing.xml", "no such feed"),
        (f"https://{PRIVATE_HOST}/feed.xml", "not public"),
        ("http://127.0.0.1:8780/health", "not public"),
        ("ftp://example.com/feed.xml", "feed URL"),
    ],
)
async def test_list_feed_episodes_refuses(alice, feed, message):
    with pytest.raises(ToolError, match=message):
        await alice.call("list_feed_episodes", feed=feed)


async def test_episode_is_queued_claimed_and_saved(new_user, tag):
    user = await new_user("podcast")
    link = f"{feed_url(tag)}#guid={tag}-1"

    resolved = await user.call("resolve_link", link=link)
    assert resolved["supported"] is True and resolved["exists"] is True
    assert resolved["item"]["title"] == f"Episode one of {tag}"
    assert resolved["item"]["url"] == f"https://cdn.podcast.example/{tag}-1.mp3"

    q = await user.call("enqueue", link=link, origin="page")
    assert q["outcome"] == "queued"
    item = q["entry"]["item"]
    assert (item["platform"], item["platform_id"], item["media_type"]) == (
        "podcast",
        link,
        "audio",
    )
    assert item["title"] == f"Episode one of {tag}"
    assert item["creator"] == f"Show {tag}"
    assert item["url"] == f"https://cdn.podcast.example/{tag}-1.mp3"
    assert item["creator_id"] == feed_url(tag)
    assert item["creator_url"] == f"https://show.podcast.example/{tag}"
    assert item["duration_seconds"] == 2700 and item["language"] == "en"
    assert item["published_at"].startswith("2025-12-01T10:00:00")
    assert item["source_category"] == "Technology"
    # No cover of its own: the show's.
    assert item["thumbnail_url"] == f"https://img.podcast.example/{tag}.jpg"

    # The audio file link is its own item: a feed's enclosure is not trusted as an alias.
    again = await user.call("enqueue", link=f"https://cdn.podcast.example/{tag}-1.mp3")
    assert again["outcome"] == "queued"
    assert again["entry"]["item"]["item_id"] != item["item_id"]
    await user.call("delete_summary", item=again["entry"]["item"]["item_id"])

    claim = (await user.call("claim_next"))["entry"]
    assert claim["item"]["item_id"] == item["item_id"]
    assert claim["item"]["platform_id"] == link
    saved = await user.call(
        "save_summary",
        item=item["item_id"],
        summary={**SUMMARY, "transcriptSource": "speech_to_text"},
        origin="skill:run-queue",
    )
    assert saved["entry"]["state"] == "done"
    assert (await user.call("claim_next"))["entry"] is None


async def test_a_feed_cannot_take_over_another_items_audio_link(new_user, tag):
    """A feed whose enclosure names an audio file already stored neither joins nor renames it."""
    user = await new_user("audiofirst")
    audio_link = f"https://cdn.podcast.example/{tag}-2.mp3"
    audio = await user.call("enqueue", link=audio_link)
    audio_item = audio["entry"]["item"]
    assert audio_item["platform_id"] == audio_link
    picked = await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-2")
    assert picked["outcome"] == "queued"
    assert picked["entry"]["item"]["item_id"] != audio_item["item_id"]
    again = await user.call("resolve_link", link=audio_link)
    assert again["item"]["item_id"] == audio_item["item_id"]
    assert again["item"]["title"] == audio_item["title"]
    assert again["item"]["creator"] == audio_item["creator"]


async def test_a_feed_pick_does_not_claim_its_audio_link(new_user, tag):
    """Picking from a feed first does not make the feed's item answer for the audio link."""
    user = await new_user("feedfirst")
    picked = await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-1")
    other = await new_user("audiolater")
    audio = await other.call("enqueue", link=f"https://cdn.podcast.example/{tag}-1.mp3")
    assert audio["entry"]["item"]["item_id"] != picked["entry"]["item"]["item_id"]
    assert audio["entry"]["item"]["title"] != f"Episode one of {tag}"


async def test_a_podcast_can_be_held_longer_than_a_video(new_user, tag, vid):
    """podcast_lease_seconds applies to podcast episodes only; other items keep lease_seconds."""
    from datetime import datetime

    def held(entry):
        start = datetime.fromisoformat(entry["claimed_at"])
        return (
            datetime.fromisoformat(entry["lease_expires_at"]) - start
        ).total_seconds()

    user = await new_user("leases")
    await user.call("enqueue", link=vid(1))
    await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-1")
    video = (await user.call("claim_next", podcast_lease_seconds=3600))["entry"]
    episode = (await user.call("claim_next", podcast_lease_seconds=3600))["entry"]
    assert video["item"]["platform"] == "youtube" and round(held(video)) == 900
    assert episode["item"]["platform"] == "podcast" and round(held(episode)) == 3600

    # Without it, a podcast gets the ordinary lease, as before.
    await user.call("fail_job", item=episode["item"]["item_id"], error="x")
    await user.call("enqueue", link=f"{feed_url(tag)}#guid={tag}-1")
    again = (await user.call("claim_next", lease_seconds=120))["entry"]
    assert again and round(held(again)) == 120


async def test_unknown_episode_is_refused(alice, tag):
    link = f"{feed_url(tag)}#guid=no-such-episode"
    r = await alice.call("resolve_link", link=link)
    assert r["exists"] is False and r["item"]["item_id"] is None
    with pytest.raises(ToolError, match="no such item"):
        await alice.call("enqueue", link=link)
