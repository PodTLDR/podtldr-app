"""The library page, the setup skill that publishes it, and the server must agree on tool names.

The page may call only the tools the setup skill declares in the artifact's capabilities, and every
one of those must be a tool the Pod TLDR server exposes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "pod-tldr"
PAGE = PLUGIN / "page" / "index.html"
SETUP = PLUGIN / "skills" / "library-setup" / "SKILL.md"
SERVER_APP = ROOT / "server" / "src" / "summarizer_mcp" / "app.py"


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
    assert [s["server"] for s in servers] == ["Pod TLDR"]
    declared = set(servers[0]["tools"])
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
    assert 'var SERVER = "Pod TLDR";' in page_script()
    setup = re.sub(r"[\s>]+", " ", SETUP.read_text(encoding="utf-8"))
    assert "named exactly `Pod TLDR`" in setup
    servers = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert list(servers["mcpServers"]) == ["Pod TLDR"]


def test_page_has_no_artifact_store_or_cloud_trigger():
    js = page_script()
    for gone in ('use("db")', "fire_trigger", "trig_", "Claude Code Remote"):
        assert gone not in js, gone


def test_summary_page_points_at_the_plugin_page():
    link = ROOT / "summary-page" / "index.html"
    assert link.resolve() == PAGE.resolve()
