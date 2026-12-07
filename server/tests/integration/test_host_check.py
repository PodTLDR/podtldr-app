"""Only the public address is served: a foreign Host header gets 421, signed in or not."""

from __future__ import annotations

import httpx
import pytest

from .conftest import free_port, serve

pytestmark = pytest.mark.integration

FOREIGN = "evil.example.com"

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "host-check", "version": "0"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


async def post_mcp(server: str, token: str | None, host: str | None = None):
    headers = dict(MCP_HEADERS)
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if host is not None:
        headers["Host"] = host
    async with httpx.AsyncClient(base_url=server, timeout=5) as http:
        return await http.post("/mcp", json=INITIALIZE, headers=headers)


PUBLIC = "mcp.podtldr.test"


@pytest.fixture(scope="module")
def public_server(settings):
    """A second server whose PUBLIC_BASE_URL is not a loopback address.

    The main `server` fixture uses 127.0.0.1, which FastMCP accepts whatever the
    allow list says, so it cannot show that the public host itself is allowed.
    This one is reached on 127.0.0.1 with `Host: mcp.podtldr.test`.
    """
    port = free_port()
    with serve(
        settings.model_copy(
            update={"port": port, "public_base_url": f"https://{PUBLIC}"}
        )
    ):
        yield f"http://127.0.0.1:{port}"


async def test_valid_token_on_own_host_is_served(alice, server):
    r = await post_mcp(server, alice.token)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("host", [PUBLIC, f"{PUBLIC}:443"])
async def test_public_host_is_served(alice, public_server, host):
    r = await post_mcp(public_server, alice.token, host=host)
    assert r.status_code == 200, r.text
    r = await post_mcp(public_server, None, host=host)
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Bearer")


async def test_public_server_refuses_foreign_host(alice, public_server):
    r = await post_mcp(public_server, alice.token, host=FOREIGN)
    assert r.status_code == 421, r.text


@pytest.mark.parametrize("host", [FOREIGN, f"{FOREIGN}:443"])
async def test_valid_token_on_foreign_host_is_refused(alice, server, host):
    r = await post_mcp(server, alice.token, host=host)
    assert r.status_code == 421, r.text


async def test_no_token_on_foreign_host_is_refused_before_sign_in(server):
    r = await post_mcp(server, None, host=FOREIGN)
    assert r.status_code == 421, r.text
    assert "www-authenticate" not in r.headers


async def test_no_token_on_own_host_still_asks_for_sign_in(server):
    r = await post_mcp(server, None)
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Bearer")


async def test_watch_pending_on_foreign_host_is_refused(new_user, server):
    user = await new_user("host-watch")
    token = (await user.call("create_device_token", name="laptop"))["token"]
    async with httpx.AsyncClient(base_url=server, timeout=5) as http:
        own = await http.get(
            "/watch/pending", headers={"Authorization": f"Bearer {token}"}
        )
        foreign = await http.get(
            "/watch/pending",
            headers={"Authorization": f"Bearer {token}", "Host": FOREIGN},
        )
    assert own.status_code == 200
    assert foreign.status_code == 421
