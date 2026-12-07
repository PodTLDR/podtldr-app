"""The privacy and terms pages are public, self-contained and linked from the consent page."""

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from summarizer_mcp.app import create_asgi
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
    ("path", "heading", "other"),
    [
        ("/privacy", "Privacy Policy", "/terms"),
        ("/terms", "Terms of Service", "/privacy"),
    ],
)
def test_policy_page(client, path, heading, other):
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "unsafe-inline" not in r.headers["content-security-policy"]
    assert f"<h1>{heading}</h1>" in r.text
    assert f'href="{other}"' in r.text
    assert "<script" not in r.text and "noindex" not in r.text
    assert "info@podtldr.app" in r.text
    # Google's brand check compares this with the sign-in app's name.
    assert f"<title>{heading} · Pod TLDR</title>" in r.text
    assert "PodTLDR" not in r.text


def test_consent_page_links_policies(client):
    page = client.get("/oauth/consent?authorization_id=abcdefgh").text
    assert 'href="/privacy"' in page and 'href="/terms"' in page
    assert client.get("/oauth/static/privacy.html").status_code == 404


def test_consent_fonts_are_served_from_the_server(client):
    page = client.get("/oauth/consent?authorization_id=abcdefgh")
    assert "font-src 'self'" in page.headers["content-security-policy"]
    css = client.get("/oauth/static/consent.css").text
    for name in ("geist-5.3.0-latin-wght.woff2", "geist-mono-5.3.0-latin-wght.woff2"):
        assert f"/oauth/static/vendor/{name}" in css
        font = client.get(f"/oauth/static/vendor/{name}")
        assert font.status_code == 200
        assert font.headers["content-type"] == "font/woff2"
        assert font.content[:4] == b"wOF2"


@pytest.mark.parametrize(
    "path", ["/oauth/consent?authorization_id=abcdefgh", "/privacy", "/terms"]
)
def test_pages_have_the_logo_as_favicon(client, path):
    assert '<link rel="icon" href="/oauth/static/favicon.svg"' in client.get(path).text


def test_favicon_is_the_design_system_logo(client):
    r = client.get("/oauth/static/favicon.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    logo = Path(__file__).resolve().parents[3] / "design" / "logo.svg"
    if logo.exists():  # not in the server's Docker build context
        assert r.content == logo.read_bytes()


def test_favicon_ico_is_served_at_the_root(client):
    r = client.get("/favicon.ico")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/x-icon"
    assert r.content[:4] == b"\x00\x00\x01\x00"  # ICO header
