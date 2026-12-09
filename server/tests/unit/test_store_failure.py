import httpx
import pytest

from summarizer_mcp.app import SUPPORT_EMAIL, _store_failure
from summarizer_mcp.store import Store, StoreError


def message(status: int, code: str | None) -> str:
    return str(_store_failure(StoreError(status, code, "detail")))


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "PGRST301"), (403, "PGRST303"), (401, None)],
)
def test_expired_sign_in_says_how_to_reconnect(status, code):
    m = message(status, code)
    assert "sign-in has expired" in m
    assert "/mcp" in m and "Connectors" in m
    assert "another app" in m


def test_rate_limit_says_to_wait():
    assert "Wait a minute" in message(429, None)


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_outage_says_to_try_again_and_who_to_tell(status):
    m = message(status, "unreachable")
    assert "Try again in a minute" in m
    assert SUPPORT_EMAIL in m


@pytest.mark.parametrize(
    ("status", "code"), [(400, "22P02"), (403, "42501"), (409, None)]
)
def test_other_refusals_name_the_error_and_who_to_tell(status, code):
    m = message(status, code)
    assert f"error {status} {code or 'unknown'}" in m
    assert SUPPORT_EMAIL in m
    # PostgREST's own message can hold internals; it stays in the server log.
    assert "detail" not in m


def test_refused_server_key_says_reconnecting_will_not_help():
    e = StoreError(401, None, "Invalid API key", server_key_refused=True)
    m = str(_store_failure(e))
    assert "sign-in has expired" not in m
    assert "Reconnecting will not fix this" in m
    assert SUPPORT_EMAIL in m
    assert "Invalid API key" not in m


def _store(status: int, body: dict) -> Store:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    return Store(
        httpx.AsyncClient(transport=transport),
        "https://store.example",
        "publishable",
        "secret",
    )


async def _error(call) -> StoreError:
    with pytest.raises(StoreError) as info:
        await call
    return info.value


async def test_401_on_a_users_own_call_is_their_sign_in():
    store = _store(401, {"code": "PGRST303", "message": "JWT expired"})
    e = await _error(store.get_entry("user-jwt", "item"))
    assert not e.server_key_refused
    assert "sign-in has expired" in str(_store_failure(e))


async def test_401_on_a_call_with_the_secret_key_is_the_servers_problem():
    store = _store(401, {"code": "PGRST301", "message": "JWT invalid"})
    e = await _error(store.find_item("youtube", "abc"))
    assert e.server_key_refused


async def test_401_for_a_refused_api_key_is_the_servers_problem():
    store = _store(401, {"message": "Invalid API key", "hint": "Double check"})
    e = await _error(store.get_entry("user-jwt", "item"))
    assert e.server_key_refused


async def test_other_refusals_on_server_calls_keep_their_status():
    store = _store(403, {"code": "42501", "message": "permission denied"})
    e = await _error(store.find_item("youtube", "abc"))
    assert not e.server_key_refused
    assert "error 403 42501" in str(_store_failure(e))
