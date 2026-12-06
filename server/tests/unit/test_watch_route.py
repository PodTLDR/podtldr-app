"""/watch/pending refuses anything that is not a well-formed device token before touching the database."""

import pytest
from starlette.testclient import TestClient

from summarizer_mcp.app import RateLimit, client_key, create_asgi
from summarizer_mcp.config import Settings


@pytest.fixture
def client():
    settings = Settings(
        public_base_url="https://summarizer.example.com",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="publishable",
        supabase_secret_key="secret",
    )
    return TestClient(create_asgi(settings), base_url="https://summarizer.example.com")


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "Bearer",
        "Bearer ptd_short",
        "Basic ptd_" + "A" * 43,
        "Bearer ptd_" + "A" * 42 + "!",
        "Bearer eyJhbGciOiJFUzI1NiJ9.e30.sig",
    ],
)
def test_malformed_tokens_get_401_without_a_lookup(client, header, monkeypatch):
    def no_lookup(*_a, **_k):
        raise AssertionError("must not reach the database")

    monkeypatch.setattr("summarizer_mcp.store.Store.device_pending", no_lookup)
    headers = {"Authorization": header} if header is not None else {}
    r = client.get("/watch/pending", headers=headers)
    assert r.status_code == 401
    assert r.json() == {"error": "invalid_token"}
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["www-authenticate"].startswith("Bearer")


def test_only_get(client):
    assert client.post("/watch/pending").status_code == 405


def test_one_client_is_rate_limited(client):
    codes = [client.get("/watch/pending").status_code for _ in range(31)]
    assert codes[:30] == [401] * 30
    assert codes[30] == 429
    r = client.get("/watch/pending")
    assert r.headers["retry-after"] == "60" and r.json() == {"error": "rate_limited"}


def test_rate_limit_window_slides_and_keys_are_separate():
    rl = RateLimit(2, window=60)
    assert rl.allow("a", 0) and rl.allow("a", 1) and not rl.allow("a", 2)
    assert rl.allow("b", 2)
    assert rl.allow("a", 61)
    small = RateLimit(1, window=60, max_keys=2)
    assert small.allow("x", 0) and small.allow("y", 0)
    assert small.allow("z", 120)  # old keys are dropped once the table is full
    assert set(small.hits) == {"z"}


def _request(headers: dict, client: str = "10.0.0.1"):
    from starlette.requests import Request

    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (client, 1234)})


def test_behind_googles_front_end_the_appended_address_counts():
    # The caller wrote the first entry; Google appended the last one.
    r = _request({"X-Forwarded-For": "6.6.6.6, 203.0.113.7"}, client="6.6.6.6")
    assert client_key(r, trust_any_proxy=True) == "203.0.113.7"
    assert client_key(_request({}), trust_any_proxy=True) == "10.0.0.1"


def test_without_a_trusted_proxy_the_header_is_ignored():
    r = _request({"X-Forwarded-For": "6.6.6.6"}, client="10.0.0.1")
    assert client_key(r, trust_any_proxy=False) == "10.0.0.1"


def test_spoofed_first_entries_share_one_quota():
    settings = Settings(
        public_base_url="https://summarizer.example.com",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="publishable",
        supabase_secret_key="secret",
        forwarded_allow_ips="*",
        watch_rate_per_minute=3,
    )
    c = TestClient(create_asgi(settings), base_url="https://summarizer.example.com")
    codes = [
        c.get(
            "/watch/pending", headers={"X-Forwarded-For": f"1.1.1.{n}, 198.51.100.9"}
        ).status_code
        for n in range(4)
    ]
    assert codes == [401, 401, 401, 429]
