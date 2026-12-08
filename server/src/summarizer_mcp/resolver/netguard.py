"""Fetching a URL a user named, without letting it reach anything private.

A podcast feed lives on any host, so the server fetches links a user chose. Every
hop (the first request and each redirect) is checked the same way:

* http or https only, no user name or password in the link;
* the host name is looked up here, and every address it has must be public
  (no loopback, private, link-local, carrier-grade NAT, multicast or reserved
  range, and no IPv6 form that embeds one of those);
* the request goes to the address that was checked, with the original host in
  the Host header and in TLS SNI, so a second DNS answer cannot swap in a
  private address between the check and the connection;
* at most ``MAX_REDIRECTS`` redirects, a byte cap on the body (from
  Content-Length and while reading), and a deadline over the whole fetch.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import httpx

MAX_REDIRECTS = 5
REDIRECTS = (301, 302, 303, 307, 308)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], Awaitable[list[str]]]

# Ranges is_global does not already exclude but that lead back into IPv4 space.
_EMBEDS_V4 = (
    ipaddress.ip_network("64:ff9b::/96"),  # NAT64
    ipaddress.ip_network("64:ff9b:1::/48"),  # local-use NAT64
    ipaddress.ip_network("2002::/16"),  # 6to4
    ipaddress.ip_network("2001::/32"),  # Teredo
)


class BlockedURL(Exception):
    """The link may not be fetched: wrong scheme, or a private or unknown host."""


class FetchFailed(Exception):
    """The host could not be asked, or its answer was too large or too slow."""


@dataclass(frozen=True)
class Fetched:
    url: str  # after redirects
    status: int
    headers: httpx.Headers
    body: bytes


def is_public(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_public(ip.ipv4_mapped)
        if any(ip in net for net in _EMBEDS_V4):
            return False
    return ip.is_global and not ip.is_multicast


async def system_resolve(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise FetchFailed(f"the host {host} could not be found") from e
    return [str(info[4][0]) for info in infos]


def check_url(url: str) -> SplitResult:
    """Parse and check the parts of a link that need no lookup."""
    try:
        u = urlsplit(url)
        _ = u.port
    except ValueError as e:
        raise BlockedURL("not a valid link") from e
    if u.scheme not in ("http", "https") or not u.hostname:
        raise BlockedURL("only http and https links can be read")
    if u.username or u.password:
        raise BlockedURL("links with a user name or password are not read")
    return u


async def pick_address(u: SplitResult, resolve: Resolver) -> str:
    host = (u.hostname or "").rstrip(".")
    port = u.port or (443 if u.scheme == "https" else 80)
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        if host.lower() == "localhost" or host.lower().endswith(".localhost"):
            raise BlockedURL("that host is not public") from None
        try:
            addresses = [
                ipaddress.ip_address(a.split("%", 1)[0])
                for a in await resolve(host, port)
            ]
        except ValueError as e:
            raise FetchFailed("the host's address could not be read") from e
    if not addresses:
        raise FetchFailed(f"the host {host} could not be found")
    # Every address must be public: a host that also answers with a private one
    # could be picked on a retry, so it is refused outright.
    if not all(is_public(a) for a in addresses):
        raise BlockedURL("that host is not public")
    return str(addresses[0])


def _pinned(u: SplitResult, address: str) -> tuple[str, dict[str, str], dict]:
    ip = ipaddress.ip_address(address)
    netloc = f"[{ip}]" if ip.version == 6 else str(ip)
    if u.port:
        netloc += f":{u.port}"
    target = urlunsplit((u.scheme, netloc, u.path or "/", u.query, ""))
    host_header = (u.hostname or "") + (f":{u.port}" if u.port else "")
    extensions = {"sni_hostname": u.hostname} if u.scheme == "https" else {}
    return target, {"Host": host_header}, extensions


async def safe_fetch(
    http: httpx.AsyncClient,
    url: str,
    *,
    method: str = "GET",
    max_bytes: int,
    accept: str = "*/*",
    deadline: float = 15.0,
    resolve: Resolver = system_resolve,
) -> Fetched:
    """Fetch a public http(s) URL, following redirects by hand. Raises BlockedURL or FetchFailed."""
    try:
        async with asyncio.timeout(deadline):
            return await _fetch(http, url, method, max_bytes, accept, resolve)
    except TimeoutError as e:
        raise FetchFailed("the host took too long to answer") from e


async def _fetch(
    http: httpx.AsyncClient,
    url: str,
    method: str,
    max_bytes: int,
    accept: str,
    resolve: Resolver,
) -> Fetched:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        u = check_url(current)
        address = await pick_address(u, resolve)
        target, headers, extensions = _pinned(u, address)
        request = http.build_request(
            method,
            target,
            headers={**headers, "Accept": accept},
            extensions=extensions,
        )
        try:
            response = await http.send(request, stream=True)
        except httpx.HTTPError as e:
            raise FetchFailed(f"the host did not answer ({type(e).__name__})") from e
        try:
            if response.status_code in REDIRECTS:
                location = response.headers.get("location")
                if not location:
                    raise FetchFailed("the host sent a redirect with no address")
                current = urljoin(current, location.strip())
                continue
            body = bytearray()
            if method != "HEAD":
                length = response.headers.get("content-length")
                if length and length.isdigit() and int(length) > max_bytes:
                    raise FetchFailed("the answer is too large")
                try:
                    async for chunk in response.aiter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            raise FetchFailed("the answer is too large")
                except httpx.HTTPError as e:
                    raise FetchFailed(
                        f"the answer was cut off ({type(e).__name__})"
                    ) from e
            return Fetched(current, response.status_code, response.headers, bytes(body))
        finally:
            await response.aclose()
    raise FetchFailed("too many redirects")
