import pytest

from summarizer_mcp.app import SUPPORT_EMAIL, _store_failure
from summarizer_mcp.store import StoreError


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
