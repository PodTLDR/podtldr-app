"""The plugin's own server entry, and the tool names the skills tell people to allow.

Claude Code names a plugin server's tools mcp__plugin_<plugin>_<server>__<tool>, with every
character outside [A-Za-z0-9_-] turned into "_". The claude.ai connector's tools are
mcp__claude_ai_Pod_TLDR__<tool>. A headless run may get either, so the cron line allows both.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "pod-tldr"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
MCP_JSON = PLUGIN / ".mcp.json"
SETUP = PLUGIN / "skills" / "library-setup" / "SKILL.md"
WATCHER = PLUGIN / "watcher" / "pod_tldr_watch.py"
REFERENCE = PLUGIN / "reference" / "pod-tldr.md"
SERVER_APP = ROOT / "server" / "src" / "summarizer_mcp" / "app.py"

URL = "https://mcp.podtldr.app/mcp"
CONNECTOR_PREFIX = "mcp__claude_ai_Pod_TLDR__"
QUEUE_TOOLS = {"get_settings", "claim_next", "save_summary", "fail_job"}

# Every doc that names tools in full: the plugin's text files and the READMEs.
DOCS = [
    *(
        f
        for f in PLUGIN.rglob("*")
        if f.is_file() and f.suffix in {".md", ".json", ".html", ".py"}
    ),
    ROOT / "README.md",
]
# A full tool name in either known form: the prefix runs to the first "__".
FULL_NAME = re.compile(r"mcp__((?:plugin|claude_ai)_[A-Za-z0-9_-]*?)__([a-z_]*)")


def _normalize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


def plugin_server() -> tuple[str, dict]:
    servers = json.loads(MCP_JSON.read_text(encoding="utf-8"))["mcpServers"]
    assert len(servers) == 1, "the plugin ships exactly one server"
    return next(iter(servers.items()))


def plugin_prefix() -> str:
    plugin = json.loads(MANIFEST.read_text(encoding="utf-8"))["name"]
    name, _ = plugin_server()
    return f"mcp__{_normalize(f'plugin:{plugin}:{name}')}__"


def server_tools() -> set[str]:
    src = SERVER_APP.read_text(encoding="utf-8")
    return set(re.findall(r"@mcp\.tool\([^)]*\)\s*\n\s*async def (\w+)\(", src, re.S))


def test_plugin_server_is_the_hosted_http_endpoint():
    _, cfg = plugin_server()
    assert cfg == {"type": "http", "url": URL}


def test_server_name_is_one_codex_accepts():
    """Codex refuses to start a server whose name has any other character, such as a space."""
    name, _ = plugin_server()
    assert re.fullmatch(r"[a-zA-Z0-9_:@/.-]+", name), name


def test_docs_give_the_sign_in_name_of_the_plugin_server():
    name, _ = plugin_server()
    for doc in [*DOCS, ROOT / "site" / "index.html"]:
        for said in re.findall(
            r"plugin:pod-tldr:(Pod.TLDR)", doc.read_text(encoding="utf-8")
        ):
            assert said == name, doc.relative_to(ROOT)


def test_watcher_allows_both_tool_name_forms():
    src = WATCHER.read_text(encoding="utf-8")
    for prefix in (CONNECTOR_PREFIX, plugin_prefix()):
        assert f'["{prefix}" + t for t in QUEUE_TOOLS]' in src, prefix


def test_documented_prefix_matches_the_manifest():
    prefix = plugin_prefix()
    assert prefix == "mcp__plugin_pod-tldr_Pod_TLDR__"
    longest = max(server_tools(), key=len)
    assert len(prefix + longest) <= 64, "tool names must fit in 64 characters"
    assert prefix in REFERENCE.read_text(encoding="utf-8")


def test_cron_line_allows_both_tool_name_forms():
    text = SETUP.read_text(encoding="utf-8")
    m = re.search(r'claude -p "/pod-tldr:run-queue" --allowedTools "([^"]+)"', text)
    assert m, "the setup skill must give the headless cron line"
    allowed = set(m.group(1).split(","))
    for prefix in (CONNECTOR_PREFIX, plugin_prefix()):
        tools = {a[len(prefix) :] for a in allowed if a.startswith(prefix)}
        assert tools == QUEUE_TOOLS, f"{prefix}: {sorted(tools)}"
    assert QUEUE_TOOLS <= server_tools()


def test_every_full_tool_name_uses_a_known_prefix():
    prefixes = {CONNECTOR_PREFIX, plugin_prefix()}
    tools = server_tools()
    found = 0
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8")
        for m in FULL_NAME.finditer(text):
            found += 1
            where = f"{doc.relative_to(ROOT)}: {m.group(0)}"
            assert f"mcp__{m.group(1)}__" in prefixes, where
            assert not m.group(2) or m.group(2) in tools, where
    assert found, "expected the docs to name tools in full"


# The server dropped summary sharing and reuse (PR 15) and refuses unknown
# arguments, so none of these may come back in the plugin or its page.
DROPPED = re.compile(
    r"\b(?:shar(?:e|ed|es|ing)\w*|reus\w*|summary_source|withdraw\w*)", re.I
)


def test_no_sharing_or_reuse_left():
    hits = [
        f"{doc.relative_to(ROOT)}:{n}: {line.strip()}"
        for doc in DOCS
        for n, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1)
        if "vendor" not in doc.parts and DROPPED.search(line)
    ]
    assert not hits, "\n".join(hits)
