"""What the plugin directory listing needs: an icon, a privacy policy, and no installs."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "pod-tldr"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
ICON = PLUGIN / ".claude-plugin" / "icon.png"
SCRIPT = PLUGIN / "skills" / "summarize" / "scripts" / "fetch_transcript.py"
AUDIO = SCRIPT.with_name("fetch_audio_transcript.py")
README = PLUGIN / "README.md"


def test_icon_is_a_square_png_the_directory_accepts():
    data = ICON.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert width == height
    assert 512 <= width <= 2048
    assert len(data) < 2 * 1024 * 1024


def test_manifest_links_the_privacy_policy():
    assert (
        json.loads(MANIFEST.read_text())["privacyPolicyUrl"]
        == "https://mcp.podtldr.app/privacy"
    )


# The directory refuses a plugin that downloads code and runs it (RUNTIME_FETCH_EXEC).
INSTALLS = re.compile(
    r"\b(uvx|npx|bunx|pipx|uv (run|pip|tool)|pip3? install|(brew|apt|apt-get) install)\b"
    r"|^# /// script|curl[^\n]*\|\s*(ba)?sh\b"
    r"""|["'](uv|uvx|pip|npx)["']""",
    re.M,
)


def test_the_plugin_installs_nothing():
    files = [p for p in PLUGIN.rglob("*") if p.suffix in (".py", ".md", ".json")]
    assert SCRIPT in files and AUDIO in files
    for path in files:
        found = INSTALLS.search(path.read_text(encoding="utf-8"))
        assert not found, (str(path.relative_to(PLUGIN)), found.group(0))


def test_the_readme_names_the_tested_faster_whisper_and_pyav():
    import importlib.util

    spec = importlib.util.spec_from_file_location("fat_pins", AUDIO)
    fat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fat)
    needs = re.search(r"- \*\*Needs faster-whisper.*", README.read_text()).group(0)
    for version in (fat.LOCAL_VERSION, "18.1.1", *fat.AV_PINS.values()):
        assert version in needs
