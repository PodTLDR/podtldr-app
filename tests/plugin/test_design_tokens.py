"""Every surface's copy of the design tokens must match design/tokens.css.

The library page and the server's consent pages can't load design/tokens.css, so each
keeps its own copy of the tokens it uses. This catches a copy that drifts.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOKENS = ROOT / "design" / "tokens.css"
COPIES = [
    ROOT / "plugins" / "pod-tldr" / "page" / "index.html",
    ROOT / "server" / "src" / "summarizer_mcp" / "view" / "library.html",
    ROOT / "server" / "src" / "summarizer_mcp" / "static" / "consent.css",
    ROOT / "site" / "style.css",
]
DECL = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;]+);")


def blocks(css: str) -> dict[str, dict[str, str]]:
    """Token values in the light block and in each of the two dark blocks."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out: dict[str, dict[str, str]] = {}
    patterns = {
        "light": r"(?<![\w\]\)])\s:root\s*\{([^}]*)\}",
        "dark-media": r":root:not\(\[data-theme=\"light\"\]\)\s*\{([^}]*)\}",
        "dark-attr": r":root\[data-theme=\"dark\"\]\s*\{([^}]*)\}",
    }
    for name, pat in patterns.items():
        m = re.search(pat, "\n" + css)
        assert m, f"no {name} token block"
        out[name] = {k: " ".join(v.split()) for k, v in DECL.findall(m.group(1))}
    return out


def test_dark_blocks_agree():
    t = blocks(TOKENS.read_text(encoding="utf-8"))
    assert t["dark-media"] == t["dark-attr"]
    assert set(t["dark-media"]) <= set(t["light"])


@pytest.mark.parametrize("copy", COPIES, ids=lambda p: p.name)
def test_copy_matches_tokens(copy):
    source = blocks(TOKENS.read_text(encoding="utf-8"))
    mine = blocks(copy.read_text(encoding="utf-8"))
    for block, values in mine.items():
        for token, value in values.items():
            assert token in source[block], f"{copy.name}: {token} is not a design token"
            assert value == source[block][token], (
                f"{copy.name} ({block}): {token} is {value}, design/tokens.css says {source[block][token]}"
            )
    # A copy that has a token in light mode must also have its dark values.
    for token in mine["light"]:
        if token in source["dark-media"]:
            assert token in mine["dark-media"] and token in mine["dark-attr"], (
                f"{copy.name}: {token} has no dark value"
            )
