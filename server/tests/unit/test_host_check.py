"""An unknown Host header is answered 421 on every route, before any sign-in check."""

import pytest
from starlette.testclient import TestClient

from summarizer_mcp.app import create_asgi
from summarizer_mcp.config import Settings

PUBLIC = "summarizer.example.com"


@pytest.fixture
def client():
    settings = Settings(
        public_base_url=f"https://{PUBLIC}",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="publishable",
        supabase_secret_key="secret",
        extra_allowed_hosts=["alias.example.com"],
    )
    return TestClient(create_asgi(settings), base_url=f"https://{PUBLIC}")


@pytest.mark.parametrize(
    ("method", "path", "headers"),
    [
        ("POST", "/mcp", {}),
        ("POST", "/mcp", {"Authorization": "Bearer eyJhbGciOiJFUzI1NiJ9.e30.sig"}),
        ("GET", "/watch/pending", {"Authorization": "Bearer ptd_" + "A" * 43}),
        ("GET", "/health", {}),
        ("GET", "/oauth/consent", {}),
    ],
)
@pytest.mark.parametrize("host", ["evil.example.com", "evil.example.com:443"])
def test_foreign_host_gets_421_before_auth(client, method, path, headers, host):
    def no_lookup(*_a, **_k):
        raise AssertionError("must not reach the database")

    with pytest.MonkeyPatch.context() as m:
        m.setattr("summarizer_mcp.store.Store.device_pending", no_lookup)
        r = client.request(method, path, headers={**headers, "Host": host})
    assert r.status_code == 421
    assert "www-authenticate" not in r.headers


@pytest.mark.parametrize(
    "host", [PUBLIC, f"{PUBLIC}:443", "alias.example.com", "localhost:8780"]
)
def test_allowed_hosts_are_served(client, host):
    assert client.get("/health", headers={"Host": host}).status_code == 200
    r = client.post("/mcp", headers={"Host": host})
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Bearer")
