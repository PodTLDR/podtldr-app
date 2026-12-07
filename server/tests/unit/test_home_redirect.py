"""The server's bare address sends people to the public homepage (site/)."""

import pytest
from pydantic import ValidationError
from starlette.testclient import TestClient

from summarizer_mcp.app import create_asgi
from summarizer_mcp.config import Settings

BASE = dict(
    public_base_url="https://summarizer.example.com",
    supabase_url="https://example.supabase.co",
    supabase_publishable_key="publishable",
    supabase_secret_key="secret",
)


def client(**overrides):
    return TestClient(
        create_asgi(Settings(**{**BASE, **overrides})),
        base_url="https://summarizer.example.com",
    )


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_root_redirects_to_homepage(method):
    r = client().request(method, "/", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == "https://podtldr.app"


def test_homepage_url_is_configurable():
    r = client(homepage_url="https://home.example.com/").get(
        "/", follow_redirects=False
    )
    assert r.status_code == 301
    assert r.headers["location"] == "https://home.example.com"


def test_homepage_url_must_be_http():
    with pytest.raises(ValidationError):
        Settings(**BASE, homepage_url="javascript:alert(1)")


def test_other_routes_are_unchanged():
    c = client()
    assert c.get("/privacy").status_code == 200
    assert c.get("/health").status_code == 200
