"""Device tokens and the watcher's /watch/pending check, against the real stack."""

from __future__ import annotations

import asyncio
import hashlib

import httpx
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from .conftest import SUMMARY

pytestmark = pytest.mark.integration


async def pending(server: str, token: str | None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    async with httpx.AsyncClient(base_url=server, timeout=5) as http:
        return await http.get("/watch/pending", headers=headers)


async def test_token_reads_only_its_owners_pending_count(new_user, server, vid):
    user, other = await new_user("watch"), await new_user("watch-other")
    made = await user.call("create_device_token", name="laptop")
    token = made["token"]
    assert token.startswith("ptd_") and len(token) == 47
    assert made["device_token"]["name"] == "laptop"
    assert made["device_token"]["last_used_at"] is None

    r = await pending(server, token)
    assert r.status_code == 200 and r.json() == {"pending": 0}
    assert r.headers["cache-control"] == "no-store"

    for n in range(3):
        await user.call("enqueue", link=vid(n))
    await other.call("enqueue", link=vid(9))
    assert (await pending(server, token)).json() == {"pending": 3}

    # Pending is exactly what claim_next can take.
    await user.call("claim_next")
    assert (await pending(server, token)).json() == {"pending": 2}
    claimed = 0
    while (await user.call("claim_next"))["entry"]:
        claimed += 1
    assert claimed == 2 and (await pending(server, token)).json() == {"pending": 0}

    listed = (await user.call("list_device_tokens"))["tokens"]
    assert [t["name"] for t in listed] == ["laptop"]
    assert listed[0]["last_used_at"] is not None
    assert "token" not in listed[0] and "token_hash" not in listed[0]


async def test_expired_lease_and_failed_entries_count_like_claim_next(
    new_user, server, vid
):
    user = await new_user("watch-lease")
    token = (await user.call("create_device_token", name="pc"))["token"]
    a, b = vid(1), vid(2)
    await user.call("enqueue", link=a)
    await user.call("enqueue", link=b)
    first = (await user.call("claim_next"))["entry"]["item"]["item_id"]
    second = (await user.call("claim_next"))["entry"]["item"]["item_id"]
    await user.call("fail_job", item=second, error="No captions.")
    assert (await pending(server, token)).json() == {"pending": 0}

    async with user.rest() as rest:
        await rest.patch(
            "/library_entries",
            params={"item_id": f"eq.{first}"},
            json={"lease_expires_at": "2020-01-01T00:00:00Z"},
        )
    assert (await pending(server, token)).json() == {"pending": 1}
    assert (await user.call("claim_next"))["entry"]["item"]["item_id"] == first
    await user.call("save_summary", item=first, summary=SUMMARY)
    assert (await pending(server, token)).json() == {"pending": 0}


async def test_bad_missing_and_revoked_tokens_are_refused(new_user, server):
    user = await new_user("watch-revoke")
    made = await user.call("create_device_token", name="old box")
    token, token_id = made["token"], made["device_token"]["token_id"]

    for bad in (None, "ptd_short", "x" * 47, token[:-1] + "!", "ptd_" + "A" * 43):
        r = await pending(server, bad)
        assert r.status_code == 401, bad
        assert r.headers["www-authenticate"].startswith("Bearer")
    async with httpx.AsyncClient(base_url=server, timeout=5) as http:
        r = await http.get(
            "/watch/pending", headers={"Authorization": f"Basic {token}"}
        )
        assert r.status_code == 401
        # A user's own sign-in is not a device token.
        r = await http.get(
            "/watch/pending", headers={"Authorization": f"Bearer {user.token}"}
        )
        assert r.status_code == 401

    assert (await pending(server, token)).status_code == 200
    out = await user.call("revoke_device_token", token_id=token_id)
    assert out["revoked"] is True and out["device_token"]["revoked_at"]
    assert (await pending(server, token)).status_code == 401
    again = await user.call("revoke_device_token", token_id=token_id)
    assert again["device_token"]["revoked_at"] == out["device_token"]["revoked_at"]

    # Un-revoking it directly in the database does nothing.
    async with user.rest() as rest:
        await rest.patch(
            "/device_tokens", params={"id": f"eq.{token_id}"}, json={"revoked_at": None}
        )
    assert (await pending(server, token)).status_code == 401

    missing = await user.call(
        "revoke_device_token", token_id="00000000-0000-0000-0000-000000000000"
    )
    assert missing == {"revoked": False, "device_token": None}
    with pytest.raises(ToolError):
        await user.call("revoke_device_token", token_id="not-a-uuid" * 4)


async def test_ten_live_tokens_at_most(new_user):
    user = await new_user("watch-cap")
    ids = [
        (await user.call("create_device_token", name=f"box {n}"))["device_token"][
            "token_id"
        ]
        for n in range(10)
    ]
    with pytest.raises(ToolError, match="10 live device tokens"):
        await user.call("create_device_token", name="one too many")
    await user.call("revoke_device_token", token_id=ids[0])
    assert (await user.call("create_device_token", name="replacement"))["token"]


async def test_device_tokens_hold_without_the_server(alice, bob, settings):
    """Users reach the table directly with their own token; the hash and the lookup stay out of reach."""
    made = await alice.call("create_device_token", name="alice box")
    token, token_id = made["token"], made["device_token"]["token_id"]
    digest = hashlib.sha256(token.encode()).hexdigest()

    async with alice.rest() as rest:
        r = await rest.get("/device_tokens", params={"select": "token_hash"})
        assert r.status_code in (401, 403), r.text
        r = await rest.get("/device_tokens", params={"select": "id,name"})
        assert (
            r.status_code == 200 and {"id": token_id, "name": "alice box"} in r.json()
        )
        r = await rest.post("/rpc/device_pending", json={"p_token_hash": digest})
        assert r.status_code in (401, 403, 404), r.text
        r = await rest.patch(
            "/device_tokens", params={"id": f"eq.{token_id}"}, json={"name": "renamed"}
        )
        assert r.status_code in (401, 403), r.text

    async with bob.rest() as rest:
        rows = (await rest.get("/device_tokens", params={"select": "id"})).json()
        assert token_id not in {r["id"] for r in rows}
        r = await rest.patch(
            "/device_tokens",
            params={"id": f"eq.{token_id}", "select": "id"},
            json={"revoked_at": "2026-01-01T00:00:00Z"},
            headers={"Prefer": "return=representation"},
        )
        assert r.json() == []
        r = await rest.post(
            "/device_tokens",
            json={"user_id": alice.user_id, "name": "planted", "token_hash": "a" * 64},
        )
        assert r.status_code in (401, 403), r.text

    async with httpx.AsyncClient(
        base_url=f"{settings.supabase_url}/rest/v1",
        timeout=10,
        headers={"apikey": settings.supabase_publishable_key},
    ) as anon:
        r = await anon.post("/rpc/device_pending", json={"p_token_hash": digest})
        assert r.status_code in (401, 403, 404), r.text
        assert (await anon.get("/device_tokens")).status_code in (401, 403)


async def test_concurrent_creations_still_stop_at_ten(new_user):
    user = await new_user("watch-race")
    results = await asyncio.gather(
        *(user.call("create_device_token", name=f"race {n}") for n in range(14)),
        return_exceptions=True,
    )
    made = [r for r in results if isinstance(r, dict)]
    refused = [r for r in results if isinstance(r, ToolError)]
    assert len(made) == 10 and len(refused) == 4
    live = [
        t
        for t in (await user.call("list_device_tokens"))["tokens"]
        if t["revoked_at"] is None
    ]
    assert len(live) == 10


async def test_open_library_shows_queue_library_and_watcher(new_user, server, vid):
    user = await new_user("view")
    first = await user.call("open_library")
    assert first["library"]["entries"] == [] and first["queue"]["entries"] == []
    assert first["watcher"] is None

    made = await user.call("create_device_token", name="desk")
    # A token that has never asked is not a watcher yet.
    assert (await user.call("open_library"))["watcher"] is None
    await pending(server, made["token"])
    waiting, done = vid(1), vid(2)
    await user.call("enqueue", link=waiting)
    await user.call("save_summary", item=done, summary=SUMMARY)

    out = await user.call("open_library", limit=5)
    assert [e["item"]["platform_id"] for e in out["queue"]["entries"]] == [waiting]
    assert out["library"]["total"] == 1
    assert out["watcher"]["name"] == "desk" and out["watcher"]["last_seen_at"]
    assert "token" not in out["watcher"]
    # Clients that show no views read the same as text.
    async with Client(StreamableHttpTransport(user.mcp_url, auth=user.token)) as c:
        raw = await c.call_tool("open_library", {"limit": 5})
    text = raw.content[0].text
    assert text.startswith("Pod TLDR library: 1 summary.\nQueue: 1 waiting.\n")
    assert '"desk" last checked in' in text
    assert raw.structured_content["library"]["total"] == 1

    # A revoked watcher is not shown.
    await user.call("revoke_device_token", token_id=made["device_token"]["token_id"])
    assert (await user.call("open_library"))["watcher"] is None
