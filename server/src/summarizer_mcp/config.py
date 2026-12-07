"""Settings, all from the environment (or a .env file next to where you run)."""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _http_url(v: str) -> str:
    v = v.rstrip("/")
    parts = urlsplit(v)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("must be an http(s) URL")
    return v


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # The address users type, without /mcp. Goes into sign-in discovery.
    public_base_url: str
    # The Supabase project as browsers and MCP clients reach it. Tokens are issued under this address.
    supabase_url: str
    # How this process reaches Supabase, when that differs (a container talking to a stack on the host).
    supabase_internal_url: str | None = None
    # Public by design; it ships in the consent page.
    supabase_publishable_key: str
    # Secret. Used only to read and write the shared items tables.
    supabase_secret_key: str
    supabase_jwt_alg: str = "ES256"

    host: str = "127.0.0.1"
    port: int = 8780
    service_name: str = "Pod TLDR"
    # The public homepage (site/). The server's bare address redirects here.
    homepage_url: str = "https://podtldr.app"
    log_level: str = "info"
    extra_allowed_hosts: list[str] = Field(default_factory=list)
    # Addresses of the reverse proxies whose X-Forwarded-* headers are trusted.
    # Comma-separated IPs or networks; never "*" unless every client is a proxy.
    forwarded_allow_ips: str = "127.0.0.1"
    # Calls to /watch/pending per client address per minute. A watcher makes one
    # every couple of minutes.
    watch_rate_per_minute: int = 30

    @field_validator("public_base_url", "supabase_url", "homepage_url")
    @classmethod
    def _required_url(cls, v: str) -> str:
        return _http_url(v)

    @field_validator("supabase_internal_url")
    @classmethod
    def _optional_url(cls, v: str | None) -> str | None:
        return None if v is None or v == "" else _http_url(v)

    @property
    def supabase_reach_url(self) -> str:
        return self.supabase_internal_url or self.supabase_url

    @property
    def supabase_origin(self) -> str:
        p = urlsplit(self.supabase_url)
        return f"{p.scheme}://{p.netloc}"

    @property
    def allowed_hosts(self) -> list[str]:
        host = urlsplit(self.public_base_url).hostname or ""
        return [host, f"{host}:*", *self.extra_allowed_hosts]
