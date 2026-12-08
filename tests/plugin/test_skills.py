"""The plugin's skills and the server must agree, and the retired artifact page must stay gone.

The library is the server's MCP Apps view now (server/tests/unit/test_library_view.py tests it).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "pod-tldr"
SETUP = PLUGIN / "skills" / "library-setup" / "SKILL.md"
SERVER_APP = ROOT / "server" / "src" / "summarizer_mcp" / "app.py"


def plugin_text() -> dict[Path, str]:
    """Every skill, reference and README the plugin ships."""
    files = [
        p for p in PLUGIN.rglob("*") if p.suffix in (".md", ".json") and p.is_file()
    ]
    return {p: p.read_text(encoding="utf-8") for p in files}


def test_the_artifact_page_is_gone():
    assert not (PLUGIN / "page").exists()
    assert not (ROOT / "summary-page").exists()
    for path, text in plugin_text().items():
        if path.name == "README.md":
            continue  # the upgrade note names what went away
        for gone in ("page_url", "page/index.html", "Artifact tool", "run_queue"):
            assert gone not in text, f"{path.relative_to(ROOT)} still says {gone}"


def test_setup_points_at_the_view():
    text = SETUP.read_text(encoding="utf-8")
    assert "open_library" in text and "Open my Pod TLDR library" in text
    assert "async def open_library(" in SERVER_APP.read_text(encoding="utf-8")


def test_connector_name_the_plugin_and_setup_give():
    setup = re.sub(r"[\s>]+", " ", SETUP.read_text(encoding="utf-8"))
    assert "named exactly `Pod TLDR`" in setup
    servers = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert list(servers["mcpServers"]) == ["Pod TLDR"]


def test_run_queue_guards_for_a_local_shell():
    skill = (PLUGIN / "skills" / "run-queue" / "SKILL.md").read_text(encoding="utf-8")
    head = skill.split("---")[1]
    assert "Summarize now" in head, "the description must route the view's button here"
    guard = skill.index("fetch_transcript.py --check")
    assert guard < skill.index("Call `claim_next`"), "check the shell before claiming"
    assert "Claim nothing" in skill


def test_transcript_check_refuses_a_cloud_session():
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
    step = text[text.index("### 3b.") : text.index("### 3c.")]
    act = step.index("Act on the exit code")
    mentions = [m.start() for m in re.finditer(r"[Rr]evoke the earlier token", step)]
    assert mentions and all(i > act for i in mentions)
    assert "Revoke only the new token" in step or "revoke only the new token" in step
