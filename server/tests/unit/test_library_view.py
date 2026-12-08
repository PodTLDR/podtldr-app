"""The library view: an MCP Apps view (ui:// resource) the server serves to every client that shows one."""

import json
import re
import shutil
import subprocess
from importlib import resources

import pytest
from fastmcp import Client
from starlette.testclient import TestClient

from summarizer_mcp.app import VIEW_URI, create_asgi, create_server, library_text
from summarizer_mcp.config import Settings
from summarizer_mcp.models import LibraryView, WatcherOut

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


def _item(n: int, **kw) -> dict:
    return {
        "item_id": f"i{n}",
        "platform": "youtube",
        "platform_id": f"vid{n:08d}",
        "url": f"https://www.youtube.com/watch?v=vid{n:08d}",
        "media_type": "video",
        **kw,
    }


def test_open_library_reads_as_text_where_no_view_shows():
    """Claude Code and the Codex CLI show no views: the tool's text must stand on its own."""
    view = LibraryView.model_validate(
        {
            "library": {
                "entries": [
                    {
                        "item": _item(
                            1, title="How  tides\nwork", creator="Sea Channel"
                        ),
                        "state": "done",
                        "origin": "page",
                        "rating": "watch",
                        "bottom_line": "The moon pulls. " * 40,
                    }
                ],
                "total": 1,
                "next_cursor": None,
            },
            "queue": {
                "entries": [
                    {
                        "item": _item(2, title="Waiting one"),
                        "state": "queued",
                        "origin": "page",
                        "attempts": 0,
                        "has_summary": False,
                    },
                    {
                        "item": _item(3),
                        "state": "failed",
                        "origin": "page",
                        "attempts": 2,
                        "has_summary": False,
                        "error": "No captions.",
                    },
                ],
                "has_more": False,
            },
            "watcher": None,
        }
    )
    text = library_text(view)
    assert text.startswith(
        "Pod TLDR library: 1 summary.\nQueue: 1 waiting, 1 failed.\n"
    )
    assert "No queue watcher has checked in" in text
    assert "- waiting · Waiting one" in text
    assert (
        "- failed · https://www.youtube.com/watch?v=vid00000003: No captions." in text
    )
    assert "- [watch] How tides work (Sea Channel): The moon pulls." in text
    assert max(len(line) for line in text.splitlines()) < 400
    assert "claude.ai, the Claude apps, ChatGPT or the Codex app" in text

    view.watcher = WatcherOut(name="laptop", last_seen_at="2026-12-09T10:00:00Z")
    view.queue.entries = []
    text = library_text(view)
    assert "Queue: empty." in text and '"laptop" last checked in' in text


def _function(js: str, name: str) -> str:
    start = js.index(f"async function {name}(")
    return js[start : js.index("\n  }\n", start) + 4]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_enqueue_link_says_whether_the_link_was_queued():
    """The feed picker shows "Added" only on success, so enqueueLink must report failure."""
    fn = _function(view_script(), "enqueueLink")
    harness = (
        "var host = {ready: true}, state = {}, linkEl = {}, OUTCOME = {queued: 'q'}, els = {};\n"
        "function $(id) { return els[id] = els[id] || {}; }\n"
        "function setStatus() {} function renderDup() {} function schedule() {}\n"
        "function loadQueue() { return Promise.resolve(); } function loadLibrary() {}\n"
        "function watchUrl(id) { return id; } function errorText(e, d) { return d; }\n"
        "var fail = false;\n"
        "async function call() { if (fail) throw new Error('no'); return {outcome: 'queued'}; }\n"
        + fn
        + "\n(async function () {\n"
        "  var ok = await enqueueLink('https://f.example/x.xml#guid=1', false, null);\n"
        "  fail = true;\n"
        "  var bad = await enqueueLink('https://f.example/x.xml#guid=1', false, null);\n"
        "  state.conn = {code: 'down'};\n"
        "  var offline = await enqueueLink('https://f.example/x.xml#guid=1', false, null);\n"
        "  console.log(JSON.stringify([ok, bad, offline, els.go.disabled]));\n"
        "})();\n"
    )
    out = subprocess.run(
        ["node", "-e", harness], capture_output=True, text=True, timeout=30
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [True, False, False, False]


def test_feed_picker_marks_added_only_on_success():
    js = view_script()
    picker = js[js.index("async function openFeed(") :]
    picker = picker[: picker.index("\n  }\n")]
    assert 'if (ok) b.textContent = "Added"' in picker
    assert "b.disabled = false" in picker
