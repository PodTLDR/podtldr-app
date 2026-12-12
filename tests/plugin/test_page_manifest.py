"""The library page, the setup skill that publishes it, and the server must agree on tool names.

The page may call only the tools the setup skill declares in the artifact's capabilities, and every
one of those must be a tool the Pod TLDR server exposes.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "pod-tldr"
PAGE = ROOT / "summary-page" / "index.html"
SETUP = PLUGIN / "skills" / "library-setup" / "SKILL.md"
SERVER_APP = ROOT / "server" / "src" / "summarizer_mcp" / "app.py"

# The connector's name in claude.ai: the plugin's own, then the one it had before 0.7.1, which some
# accounts still have.
CONNECTOR_NAMES = ["Pod_TLDR", "Pod TLDR"]


def page_script() -> str:
    html = PAGE.read_text(encoding="utf-8")
    return html[html.index("<script>") : html.rindex("</script>")]


def page_tools() -> set[str]:
    js = page_script()
    called = set(re.findall(r'\bcall\("(\w+)"', js))
    watched = set(re.findall(r'watchTool\(SERVER, "(\w+)"', js))
    return called | watched


def declared_capabilities() -> dict:
    text = SETUP.read_text(encoding="utf-8")
    block = re.search(r"```json\s*\n\s*(\{\"mcp\".*?\})\s*\n\s*```", text, re.S)
    assert block, "the setup skill must give the capabilities as a json block"
    return json.loads(block.group(1))


def server_tools() -> set[str]:
    src = SERVER_APP.read_text(encoding="utf-8")
    return set(re.findall(r"@mcp\.tool\([^)]*\)\s*\n\s*async def (\w+)\(", src, re.S))


def test_page_calls_only_declared_tools():
    caps = declared_capabilities()
    servers = caps["mcp"]["servers"]
    assert [s["server"] for s in servers] == CONNECTOR_NAMES
    declared = set(servers[0]["tools"])
    # The same server under its two names, so the page may need any tool under either.
    assert all(s["tools"] == servers[0]["tools"] for s in servers)
    used = page_tools()
    assert used, "found no tool calls in the page"
    assert used <= declared, f"page calls undeclared tools: {sorted(used - declared)}"
    assert declared <= used, f"declared but unused tools: {sorted(declared - used)}"


def test_declared_tools_exist_on_the_server():
    tools = server_tools()
    assert "list_library" in tools and len(tools) >= 11
    declared = set(declared_capabilities()["mcp"]["servers"][0]["tools"])
    assert declared <= tools, f"not server tools: {sorted(declared - tools)}"


def test_page_uses_the_connector_name_the_plugin_and_setup_give():
    names = re.search(r"var SERVERS = (\[[^\]]*\]);", page_script())
    assert names and json.loads(names.group(1)) == CONNECTOR_NAMES
    setup = re.sub(r"[\s>]+", " ", SETUP.read_text(encoding="utf-8"))
    assert f"named exactly `{CONNECTOR_NAMES[0]}`" in setup
    servers = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert list(servers["mcpServers"]) == CONNECTOR_NAMES[:1]


def test_page_has_no_artifact_store_or_cloud_trigger():
    js = page_script()
    for gone in ('use("db")', "fire_trigger", "trig_", "Claude Code Remote"):
        assert gone not in js, gone


# What the plugin directory accepts from organizations that are not Verified, plus `.py` and the
# vendored library's LICENSE until those leave the plugin too.
SHIPPABLE = {
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
}
SHIPPABLE_FOR_NOW = {".py"}


def test_the_plugin_ships_only_allowed_file_types():
    assert not PAGE.is_symlink() and PAGE.is_file()
    listed = subprocess.run(
        ["git", "ls-files", "--", str(PLUGIN)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert listed, "git lists no plugin files"
    other = [
        f
        for f in listed
        if Path(f).suffix.lower() not in SHIPPABLE | SHIPPABLE_FOR_NOW
        and Path(f).name != "LICENSE"
    ]
    assert not other, other


def test_setup_checks_the_page_hash():
    """A deleted or re-pointed tag must not get a different page published."""
    text = SETUP.read_text(encoding="utf-8")
    digest = hashlib.sha256(PAGE.read_bytes()).hexdigest()
    assert re.findall(r"\b[0-9a-f]{64}\b", text) == [digest], (
        "update the page's SHA-256 in library-setup (and bump the plugin version)"
    )


def test_setup_fetches_the_page_pinned_to_the_plugin_version():
    """The tag workflow makes pod-tldr-v<version>; the skill must ask for exactly that copy."""
    text = SETUP.read_text(encoding="utf-8")
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())[
        "version"
    ]
    url = (
        "https://raw.githubusercontent.com/PodTLDR/podtldr-app/"
        f"pod-tldr-v{version}/summary-page/index.html"
    )
    urls = re.findall(r"https://raw\.githubusercontent\.com/\S+?(?=\")", text)
    assert urls == [url]
    assert "CLAUDE_PLUGIN_ROOT}/page" not in text


def test_summarize_now_uses_room_and_setup_declares_it():
    js = page_script()
    assert 'use("room")' in js
    assert declared_capabilities().get("room") == {}
    # The platform proves the click from the call itself, so nothing may be awaited
    # between the click handler's start and sendToClaudeSession.
    handler = js[js.index("function runNow()") :]
    handler = handler[: handler.index("sendToClaudeSession")]
    assert "await" not in handler and "then(" not in handler
    assert '$("run-now").addEventListener("click", runNow)' in js
    assert 'deliver: "send"' in js and 'request: "run_queue"' in js
    # A claude.ai chat that the page would open cannot fetch transcripts.
    sendable = js[js.index("var SENDABLE") :].split(";", 1)[0]
    assert "available_if_opened" not in sendable


def test_run_queue_answers_the_page_request_and_guards_for_a_local_shell():
    skill = (PLUGIN / "skills" / "run-queue" / "SKILL.md").read_text(encoding="utf-8")
    head = skill.split("---")[1]
    assert "run_queue" in head, "the description must route the page's request here"
    guard = skill.index("fetch_transcript.py --check")
    assert guard < skill.index("Call `claim_next`"), "check the shell before claiming"
    assert "Claim nothing" in skill


def test_device_token_tools_stay_off_the_page():
    declared = set(declared_capabilities()["mcp"]["servers"][0]["tools"])
    assert not {t for t in declared if "device_token" in t}


def test_transcript_check_refuses_a_cloud_session():
    import subprocess
    import sys

    script = PLUGIN / "skills" / "summarize" / "scripts" / "fetch_transcript.py"
    run = lambda **env: subprocess.run(  # noqa: E731
        [sys.executable, str(script), "--check"],
        env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", **env},
        capture_output=True,
        text=True,
    )
    assert run().returncode == 0
    remote = run(CLAUDE_CODE_REMOTE="true")
    assert remote.returncode == 3 and "cloud session" in remote.stdout
    assert run(CLAUDE_CODE_REMOTE="false").returncode == 0


def test_reinstall_revokes_the_earlier_token_only_after_a_good_install():
    """Revoking it first would leave a still-installed old watcher with a dead token."""
    text = SETUP.read_text(encoding="utf-8")
    step = text[text.index("### 4b.") : text.index("### 4c.")]
    act = step.index("Act on the exit code")
    mentions = [m.start() for m in re.finditer(r"[Rr]evoke the earlier token", step)]
    assert mentions and all(i > act for i in mentions)
    assert "Revoke only the new token" in step or "revoke only the new token" in step


def _function(js: str, name: str) -> str:
    start = js.index(f"async function {name}(")
    return js[start : js.index("\n  }\n", start) + 4]


def _tools(name: str, status: str = "unknown", tools: int = 1) -> dict:
    return {"server": name, "authStatus": status, "tools": [{}] * tools}


NEW, OLD = CONNECTOR_NAMES
# What each connector answers ("ok", or an error code), what listTools gives (None: it rejects), then
# the names the page calls in order, the name it keeps, and the error it shows.
CONNECTORS = {
    "new install, not asked yet": (
        {NEW: "ok", OLD: "server_not_connected"},
        [_tools(NEW), _tools(OLD)],
        ([NEW], NEW, None),
    ),
    "older connector, not asked yet": (
        {NEW: "server_not_connected", OLD: "ok"},
        [_tools(NEW), _tools(OLD)],
        ([NEW, OLD], OLD, None),
    ),
    "older connector, allowed before": (
        {NEW: "server_not_connected", OLD: "ok"},
        [_tools(NEW), _tools(OLD, "connected")],
        ([OLD], OLD, None),
    ),
    "older connector, no list": (
        {NEW: "server_not_connected", OLD: "ok"},
        None,
        ([NEW, OLD], OLD, None),
    ),
    "both, the older one signed out": (
        {NEW: "ok", OLD: "needs_reauth"},
        [_tools(OLD, "needs_reauth"), _tools(NEW, "connected")],
        ([NEW], NEW, None),
    ),
    "only the older one, signed out": (
        {NEW: "server_not_connected", OLD: "needs_reauth"},
        [_tools(OLD, "needs_reauth")],
        ([OLD, NEW], OLD, "needs_reauth"),
    ),
    "neither": (
        {NEW: "server_not_connected", OLD: "server_not_connected"},
        [],
        ([NEW, OLD], NEW, "server_not_connected"),
    ),
    "two older ones, not chosen yet": (
        {NEW: "server_not_connected", OLD: "selection_required"},
        [_tools(OLD, tools=0)],
        ([OLD], OLD, "selection_required"),
    ),
    "the viewer said no": (
        {NEW: "not_in_manifest", OLD: "ok"},
        [_tools(NEW), _tools(OLD)],
        ([NEW], NEW, "not_in_manifest"),
    ),
}


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("case", CONNECTORS)
def test_page_finds_the_connector_under_either_name(case):
    answers, listed, (called, kept, error) = CONNECTORS[case]
    js = page_script()
    call = js[js.index("function call(tool") :]
    call = call[: call.index("\n  }\n") + 4]
    harness = (
        f"var SERVERS = {json.dumps(CONNECTOR_NAMES)}, SERVER = SERVERS[0], PAGE_SIZE = 50;\n"
        f"var answers = {json.dumps(answers)}, listed = {json.dumps(listed)}, calls = [], finding;\n"
        "function payloadOf(r) { return r.payload; }\n"
        "var mcp = {\n"
        "  listTools: async function () { if (!listed) throw {code: 'x'}; return {servers: listed}; },\n"
        "  callTool: async function (server, tool) {\n"
        "    calls.push([server, tool]);\n"
        "    if (answers[server] !== 'ok') throw {code: answers[server]};\n"
        "    return {payload: {entries: []}};\n"
        "  }};\n"
        + call
        + _function(js, "serverNames")
        + _function(js, "firstRead")
        + "\n(async function () {\n"
        "  var error = null, first = firstRead();\n"
        "  finding = first.catch(function () {});\n"
        # A link pasted before the name is known must go to the name that is found.
        "  var early = call('enqueue', {}).catch(function () {});\n"
        "  try { await first; } catch (e) { error = e.code; }\n"
        "  await early;\n"
        "  var reads = calls.filter(function (c) { return c[1] === 'list_library'; });\n"
        "  var adds = calls.filter(function (c) { return c[1] === 'enqueue'; });\n"
        "  console.log(JSON.stringify([reads.map(function (c) { return c[0]; }), SERVER, error, adds]));\n"
        "})();\n"
    )
    out = subprocess.run(
        ["node", "-e", harness], capture_output=True, text=True, timeout=30
    )
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [called, kept, error, [[kept, "enqueue"]]]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_enqueue_link_says_whether_the_link_was_queued():
    """The feed picker shows "Added" only on success, so enqueueLink must report failure."""
    fn = _function(page_script(), "enqueueLink")
    harness = (
        "var mcp = {}, state = {}, linkEl = {}, OUTCOME = {queued: 'q'}, els = {};\n"
        "function $(id) { return els[id] = els[id] || {}; }\n"
        "function setStatus() {} function openPaste() {} function renderDup() {}\n"
        "function refresh() {} function errorText(e, d) { return d; }\n"
        "var fail = false;\n"
        "async function call() { if (fail) throw new Error('no'); return {outcome: 'queued'}; }\n"
        + fn
        + "\n(async function () {\n"
        "  var ok = await enqueueLink('https://f.example/x.xml#guid=1', false, null);\n"
        "  fail = true;\n"
        "  var bad = await enqueueLink('https://f.example/x.xml#guid=1', false, null);\n"
        "  state.conn = 'down';\n"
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
    js = page_script()
    picker = js[js.index("async function openFeed(") :]
    picker = picker[: picker.index("\n  }\n")]
    assert 'if (ok) b.textContent = "Added"' in picker
    assert "b.disabled = false" in picker
