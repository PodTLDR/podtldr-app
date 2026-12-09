"""The data store, reached through PostgREST.

Per-user calls carry the caller's own access token, so row-level security in
Postgres decides what they touch; this process adds no user filter of its own
and could not widen access if it tried. The shared-item calls carry the service
key instead, because only the server may write shared rows.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx

log = logging.getLogger(__name__)

ENTRY_SELECT = "*,item:items(*)"
# Everything but token_hash, which signed-in users may not read.
DEVICE_TOKEN_SELECT = "id,name,created_at,last_used_at,revoked_at"


class StoreError(Exception):
    """A refused or failed store call.

    server_key_refused is set when a 401 is about this server's own keys, not the
    caller's sign-in: a call made with the secret key, or the gateway refusing the
    API key itself. Signing in again cannot fix that; the deploy's keys need fixing.
    """

    def __init__(
        self,
        status: int,
        code: str | None,
        message: str,
        *,
        server_key_refused: bool = False,
    ):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.server_key_refused = server_key_refused


class Store:
    def __init__(
        self,
        http: httpx.AsyncClient,
        supabase_url: str,
        publishable_key: str,
        secret_key: str,
    ):
        self._http = http
        self._rest = f"{supabase_url}/rest/v1"
        self._publishable = publishable_key
        self._secret = secret_key

    def _user(self, token: str) -> dict[str, str]:
        return {"apikey": self._publishable, "Authorization": f"Bearer {token}"}

    def _service(self) -> dict[str, str]:
        return {"apikey": self._secret, "Authorization": f"Bearer {self._secret}"}

    async def _send(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        *,
        params: dict | None = None,
        json: Any = None,
        prefer: str | None = None,
    ) -> Any:
        if prefer:
            headers = {**headers, "Prefer": prefer}
        try:
            r = await self._http.request(
                method, f"{self._rest}{path}", headers=headers, params=params, json=json
            )
        except httpx.HTTPError as e:
            raise StoreError(503, "unreachable", type(e).__name__) from e
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {}
            code = body.get("code") if isinstance(body, dict) else None
            message = body.get("message", "") if isinstance(body, dict) else ""
            log.warning(
                "store %s %s -> %s %s %s", method, path, r.status_code, code, message
            )
            # Supabase's gateway answers a bad apikey with 401 "Invalid API key" and no code.
            server_key_refused = r.status_code == 401 and (
                headers.get("apikey") == self._secret or "api key" in message.lower()
            )
            raise StoreError(
                r.status_code, code, message, server_key_refused=server_key_refused
            )
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    # ---- shared items, as the server -------------------------------------------------

    async def find_item(self, platform: str, platform_id: str) -> dict | None:
        rows = await self._send(
            "POST",
            "/rpc/find_item",
            self._service(),
            json={"p_platform": platform, "p_platform_id": platform_id},
        )
        return rows[0] if rows else None

    async def upsert_item(
        self,
        *,
        platform: str,
        platform_id: str,
        canonical_url: str,
        media_type: str,
        title: str | None,
        creator: str | None,
        duration_seconds: int | None,
        language: str | None,
        aliases: list[dict[str, str]],
        creator_id: str | None = None,
        creator_url: str | None = None,
        published_at: str | None = None,
        source_category: str | None = None,
        thumbnail_url: str | None = None,
    ) -> dict:
        rows = await self._send(
            "POST",
            "/rpc/upsert_item",
            self._service(),
            json={
                "p_platform": platform,
                "p_platform_id": platform_id,
                "p_canonical_url": canonical_url,
                "p_media_type": media_type,
                "p_title": title,
                "p_creator": creator,
                "p_duration_seconds": duration_seconds,
                "p_language": language,
                "p_aliases": aliases,
                "p_creator_id": creator_id,
                "p_creator_url": creator_url,
                "p_published_at": published_at,
                "p_source_category": source_category,
                "p_thumbnail_url": thumbnail_url,
            },
        )
        return rows[0]

    # ---- the caller's own rows -------------------------------------------------------

    async def enqueue(
        self, token: str, item_id: str, origin: str, resummarize: bool
    ) -> dict:
        return await self._send(
            "POST",
            "/rpc/enqueue_entry",
            self._user(token),
            json={
                "p_item_id": item_id,
                "p_origin": origin,
                "p_resummarize": resummarize,
            },
        )

    async def claim_next(
        self, token: str, lease_seconds: int, podcast_lease_seconds: int | None = None
    ) -> dict | None:
        rows = await self._send(
            "POST",
            "/rpc/claim_next_entry",
            self._user(token),
            params={"select": ENTRY_SELECT},
            json={
                "p_lease_seconds": lease_seconds,
                "p_podcast_lease_seconds": podcast_lease_seconds,
            },
        )
        return rows[0] if rows else None

    async def save_summary(
        self, token: str, item_id: str, summary: dict, origin: str
    ) -> dict:
        rows = await self._send(
            "POST",
            "/rpc/save_entry_summary",
            self._user(token),
            params={"select": ENTRY_SELECT},
            json={
                "p_item_id": item_id,
                "p_summary": summary,
                "p_origin": origin,
            },
        )
        row = rows[0]
        if not row.get("item"):
            # A brand-new entry: the item only becomes readable to this user once the
            # entry exists, which the same statement's embed cannot see yet.
            row = await self.get_entry(token, item_id) or row
        return row

    async def fail(self, token: str, item_id: str, error: str) -> dict | None:
        rows = await self._send(
            "POST",
            "/rpc/fail_entry",
            self._user(token),
            params={"select": ENTRY_SELECT},
            json={"p_item_id": item_id, "p_error": error},
        )
        return rows[0] if rows else None

    async def get_entry(self, token: str, item_id: str) -> dict | None:
        rows = await self._send(
            "GET",
            "/library_entries",
            self._user(token),
            params={"item_id": f"eq.{item_id}", "select": ENTRY_SELECT, "limit": "1"},
        )
        return rows[0] if rows else None

    async def list_queue(self, token: str, limit: int) -> list[dict]:
        return await self._send(
            "GET",
            "/library_entries",
            self._user(token),
            params={
                "state": "neq.done",
                "select": ENTRY_SELECT,
                "order": "requested_at.asc,id.asc",
                "limit": str(limit),
            },
        )

    async def search_library(
        self,
        token: str,
        query: str | None,
        rating: str | None,
        limit: int,
        offset: int,
        topic: str | None = None,
        fmt: str | None = None,
    ) -> list[dict]:
        return await self._send(
            "POST",
            "/rpc/search_library",
            self._user(token),
            json={
                "p_query": query,
                "p_rating": rating,
                "p_limit": limit,
                "p_offset": offset,
                "p_topic": topic,
                "p_format": fmt,
            },
        )

    async def delete_entry(self, token: str, item_id: str) -> bool:
        rows = await self._send(
            "DELETE",
            "/library_entries",
            self._user(token),
            params={"item_id": f"eq.{item_id}"},
            prefer="return=representation",
        )
        return bool(rows)

    async def get_settings(self, token: str) -> dict | None:
        rows = await self._send(
            "GET",
            "/user_settings",
            self._user(token),
            params={"select": "page_url,preferences", "limit": "1"},
        )
        return rows[0] if rows else None

    async def put_settings(
        self, token: str, page_url: str | None, preferences: dict
    ) -> dict:
        rows = await self._send(
            "POST",
            "/user_settings",
            self._user(token),
            params={"on_conflict": "user_id"},
            json={"page_url": page_url, "preferences": preferences},
            prefer="resolution=merge-duplicates,return=representation",
        )
        return rows[0]

    # ---- device tokens ---------------------------------------------------------------

    async def create_device_token(self, token: str, name: str, token_hash: str) -> dict:
        rows = await self._send(
            "POST",
            "/device_tokens",
            self._user(token),
            params={"select": DEVICE_TOKEN_SELECT},
            json={"name": name, "token_hash": token_hash},
            prefer="return=representation",
        )
        return rows[0]

    async def list_device_tokens(self, token: str) -> list[dict]:
        return await self._send(
            "GET",
            "/device_tokens",
            self._user(token),
            params={"select": DEVICE_TOKEN_SELECT, "order": "created_at.asc,id.asc"},
        )

    async def revoke_device_token(self, token: str, token_id: str) -> dict | None:
        rows = await self._send(
            "PATCH",
            "/device_tokens",
            self._user(token),
            params={"id": f"eq.{token_id}", "select": DEVICE_TOKEN_SELECT},
            # The database sets the time itself; any timestamp here only marks it revoked.
            json={"revoked_at": datetime.now(UTC).isoformat()},
            prefer="return=representation",
        )
        return rows[0] if rows else None

    # ---- the watcher's question, as the server ---------------------------------------

    async def device_pending(self, token_hash: str) -> int | None:
        """Pending count for the token's owner, or None for an unknown or revoked token."""
        rows = await self._send(
            "POST",
            "/rpc/device_pending",
            self._service(),
            json={"p_token_hash": token_hash},
        )
        return int(rows[0]["pending"]) if rows else None
