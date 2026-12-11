"""Pod TLDR's addition, not part of youtube-transcript-api: the few parts of
`requests` and `defusedxml` the library uses, on the standard library only."""

import http.cookiejar
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

TIMEOUT = 30  # seconds


class HTTPError(Exception):
    """An answer with a 4xx or 5xx status."""


class Response:
    def __init__(self, status_code, body, url):
        self.status_code = status_code
        self.url = url
        self.text = body.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError(f"HTTP {self.status_code} for {self.url}")


class _Cookies(http.cookiejar.CookieJar):
    def set(self, name, value, domain):
        self.set_cookie(
            http.cookiejar.Cookie(
                version=0,
                name=name,
                value=value,
                port=None,
                port_specified=False,
                domain=domain,
                domain_specified=True,
                domain_initial_dot=domain.startswith("."),
                path="/",
                path_specified=True,
                secure=False,
                expires=None,
                discard=True,
                comment=None,
                comment_url=None,
                rest={},
            )
        )


class Session:
    """Keeps its headers and cookies between requests, like requests.Session."""

    def __init__(self):
        self.headers = {}
        self.cookies = _Cookies()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def get(self, url):
        return self._send(urllib.request.Request(url, headers=self.headers))

    def post(self, url, json):
        return self._send(
            urllib.request.Request(
                url,
                data=_dumps(json),
                headers={**self.headers, "Content-Type": "application/json"},
            )
        )

    def _send(self, request):
        try:
            with self._opener.open(request, timeout=TIMEOUT) as r:
                return Response(r.status, r.read(), request.full_url)
        except urllib.error.HTTPError as e:  # an answer, checked by the caller
            with e:
                return Response(e.code, e.read(), request.full_url)


def _dumps(value):
    return json.dumps(value).encode()


def parse_xml(text):
    """Caption files declare no entities; one that does is refused (defusedxml's rule)."""
    if re.search(r"<!ENTITY", text, re.I):
        raise ValueError("the captions declare XML entities, which are not read")
    return ET.fromstring(text)
