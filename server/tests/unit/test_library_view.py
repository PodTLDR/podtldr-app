"""The library view: an MCP Apps view (ui:// resource) the server serves to every client that shows one."""

import json
import re
from importlib import resources

import pytest
from fastmcp import Client
from starlette.testclient import TestClient

from summarizer_mcp.app import VIEW_URI, create_asgi, create_server
from summarizer_mcp.config import Settings

PUBLIC = "summarizer.example.com"
SETTINGS = dict(
    public_base_url=f"https://{PUBLIC}",
    supabase_url="https://example.supabase.co",
    supabase_publishable_key="publishable",
    supabase_secret_key="secret",
)
FONT = "/view/fonts/geist-5.3.0-latin-wght.woff2"
SANDBOX = "https://0123456789abcdef0123456789abcdef.claudemcpcontent.com"


@pytest.fixture
def mcp():
    return create_server(Settings(**SETTINGS))


@pytest.fixture
def http():
    return TestClient(create_asgi(Settings(**SETTINGS)), base_url=f"https://{PUBLIC}")


def view_source() -> str:
    return (
        resources.files("summarizer_mcp")
        .joinpath("view", "library.html")
        .read_text(encoding="utf-8")
    )


def view_script() -> str:
    html = view_source()
    return html[html.index("<script>") : html.rindex("</script>")]


async def test_view_resource_is_an_mcp_app(mcp):
    async with Client(mcp) as c:
        listed = {str(r.uri): r for r in await c.list_resources()}
        assert VIEW_URI in listed
        assert listed[VIEW_URI].mime_type == "text/html;profile=mcp-app"
        read = await c.session.read_resource(VIEW_URI)
    content = read.contents[0]
    assert content.mime_type == "text/html;profile=mcp-app"
    ui = (content.meta or {})["ui"]
    domains = ui["csp"]["resourceDomains"]
    # YouTube thumbnails, and this server for the view's fonts. Nothing may be fetched directly:
    # every read and write goes through the host's tools/call.
    assert domains == ["https://i.ytimg.com", f"https://{PUBLIC}"]
    assert "connectDomains" not in ui["csp"]
    html = content.text
    assert "/*@FONTS@*/" not in html
    assert f'url("https://{PUBLIC}/view/fonts/geist-5.3.0-latin-wght.woff2")' in html
    assert "fonts.googleapis" not in html and "window.claude" not in html


async def test_open_library_renders_the_view(mcp):
    async with Client(mcp) as c:
        tools = {t.name: t for t in await c.list_tools()}
    tool = tools["open_library"]
    assert (tool.meta or {})["ui"]["resourceUri"] == VIEW_URI
    assert tool.annotations.read_only_hint is True
    out = tool.output_schema["properties"]
    assert {"library", "queue", "watcher"} <= set(out)


async def test_every_tool_has_the_hints_chatgpt_requires(mcp):
    """ChatGPT requires readOnlyHint, destructiveHint and openWorldHint; Codex runs a tool
    unattended only when the hints say it is safe."""
    async with Client(mcp) as c:
        tools = await c.list_tools()
    for t in tools:
        a = t.annotations
        assert a is not None, t.name
        for hint in ("read_only_hint", "destructive_hint", "open_world_hint"):
            assert getattr(a, hint) is not None, f"{t.name} has no {hint}"


async def test_view_calls_only_server_tools(mcp):
    async with Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    called = set(re.findall(r'\bcall\("(\w+)"', view_script()))
    assert called >= {"open_library", "list_library", "list_queue", "enqueue"}
    assert called <= names, sorted(called - names)
    # Claiming, saving and token handling belong to queue runs and setup, never to the view.
    assert not called & {
        "claim_next",
        "save_summary",
        "fail_job",
        "create_device_token",
        "revoke_device_token",
    }


def test_view_speaks_mcp_apps_and_nothing_else():
    js = view_script()
    for method in (
        '"ui/initialize"',
        '"ui/notifications/initialized"',
        '"ui/notifications/tool-result"',
        '"tools/call"',
        '"ui/open-link"',
        '"ui/notifications/size-changed"',
        '"ui/resource-teardown"',
    ):
        assert method in js, method
    for gone in (
        "window.claude",
        'use("',
        "sendToClaudeSession",
        "fetch(",
        "XMLHttpRequest",
    ):
        assert gone not in js, gone


def test_summarize_now_is_offered_only_where_the_chat_has_a_shell():
    js = view_script()
    ask = js[js.index("function canAsk()") :].split("\n", 1)[0]
    assert "host.caps.message" in ask and "/codex/i" in ask
    assert '"ui/message"' in js


def test_font_answers_the_views_sandbox_origin(http):
    r = http.get(FONT, headers={"Origin": SANDBOX})
    assert r.status_code == 200
    assert r.headers["content-type"] == "font/woff2"
    assert r.headers["access-control-allow-origin"] == "*"
    assert r.content[:4] == b"wOF2"
    assert http.get("/view/fonts/nope.woff2").status_code == 404


def test_origin_is_still_checked_everywhere_else(http):
    assert http.post("/mcp", headers={"Origin": SANDBOX}).status_code == 403
    assert http.get("/health", headers={"Origin": SANDBOX}).status_code == 403
    # The font route keeps the Host check.
    assert http.get(FONT, headers={"Host": "evil.example.com"}).status_code == 421


def test_view_keeps_the_old_pages_features():
    js = view_script()
    html = view_source()
    for feature in (
        "list_feed_episodes",  # podcast feed episode picker
        "delete_summary",  # delete, and remove from the queue
        "resummarize: true",  # Summarize again
        'class="tabs"',
        'id="topic"',
        'id="format"',
        'id="as-grid"',
        "thumbnail_url",
        '"&t="',  # YouTube time links
        '"#t="',  # podcast time links
    ):
        assert feature in html or feature in js, feature
    tabs = re.search(r"var TABS = (\[.*?\]);", js).group(1)
    assert json.loads(tabs) == [
        ["all", "All"],
        ["new", "New"],
        ["watch", "Watch"],
        ["skim", "Skim"],
        ["skip", "Skip"],
    ]
