"""The server must not serve long-lived listen streams (see create_server)."""

from summarizer_mcp.app import create_server
from summarizer_mcp.config import Settings


def test_listen_streams_are_off():
    settings = Settings(
        public_base_url="https://summarizer.example.com",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="publishable",
        supabase_secret_key="secret",
    )
    mcp = create_server(settings)
    assert mcp._mcp_server.subscriptions is None
