"""What the plugin directory listing needs: an icon, a privacy policy, and pinned installs."""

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
SKILL = PLUGIN / "skills" / "summarize" / "SKILL.md"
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


def test_transcript_api_is_pinned_the_same_everywhere():
    header = re.search(r"# dependencies = \[(.*)\]", SCRIPT.read_text()).group(1)
    pins = re.findall(r'"youtube-transcript-api==([\d.]+)"', header)
    assert len(pins) == 1, "pin youtube-transcript-api to one exact version"
    pin = pins[0]
    for path in (SCRIPT, SKILL, README):
        installs = re.findall(
            r"pip install[^\n`\"]*youtube-transcript-api((?:==[\d.]*\d)?)",
            path.read_text(),
        )
        assert installs, f"{path.name} has no pip install line"
        assert all(i == "==" + pin for i in installs), (path.name, installs)


AUDIO = PLUGIN / "skills" / "summarize" / "scripts" / "fetch_audio_transcript.py"


def header_dependencies(path: Path) -> list[str]:
    block = re.search(r"^# /// script\n(.*?)^# ///$", path.read_text(), re.M | re.S)
    toml = "\n".join(line[2:] for line in block.group(1).splitlines())
    deps = re.search(r"^dependencies = \[(.*?)\]", toml, re.M | re.S).group(1)
    return re.findall(r'"([^"]+)"', deps)


def test_every_script_dependency_is_pinned_exactly():
    for path in (SCRIPT, AUDIO):
        deps = header_dependencies(path)
        assert deps, path.name
        for dep in deps:
            assert re.match(r"^[\w.-]+==[\w.]+(;.+)?$", dep), (path.name, dep)


def test_av_install_hint_matches_the_header():
    import importlib.util

    spec = importlib.util.spec_from_file_location("fat_pins", AUDIO)
    fat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fat)
    header = {
        d.split("==")[1].split(";")[0]
        for d in header_dependencies(AUDIO)
        if d.startswith("av==")
    }
    assert header == {*fat.AV_PINS.values(), "18.1.1"}
    assert fat.AV_PIN in fat.LOCAL_DEPS
