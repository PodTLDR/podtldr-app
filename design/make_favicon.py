"""Draw design/logo.svg as the server's /favicon.ico and the plugin's icon.png.

Writes a 16, 32 and 48px favicon.ico for the server, and a 1024px square
icon.png for the plugin (the directory listing wants 512-2048px, PNG only).

Pillow can't read SVG, so this redraws the logo's shapes from the same numbers
(a 32-unit square). Run it after changing logo.svg:

    uv run --no-project --with pillow python design/make_favicon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "src" / "summarizer_mcp" / "static" / "favicon.ico"
ICON_OUT = ROOT / "plugins" / "pod-tldr" / ".claude-plugin" / "icon.png"
SIZES = [16, 32, 48]
SCALE = 16  # draw at 512px, then shrink, for smooth edges
ICON_PX = 1024


def logo(px: int) -> Image.Image:
    s = px / 32
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def circle(r: float, fill: str) -> None:
        d.ellipse(
            (16 * s - r * s, 16 * s - r * s, 16 * s + r * s, 16 * s + r * s), fill=fill
        )

    def line(x1: float, x2: float, y: float) -> None:
        h = 3.4 / 2  # half the stroke width; round caps make it a pill
        d.rounded_rectangle(
            ((x1 - h) * s, (y - h) * s, (x2 + h) * s, (y + h) * s),
            radius=h * s,
            fill="#ffffff",
        )

    circle(16, "#5fd39c")
    circle(13.6, "#2f7d5b")
    line(9.5, 22.5, 13)
    line(9.5, 17, 19)
    return img


def main() -> None:
    big = logo(max(SIZES) * SCALE)
    big.save(OUT, format="ICO", sizes=[(n, n) for n in SIZES])
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")

    icon = logo(ICON_PX * 2).resize((ICON_PX, ICON_PX), Image.Resampling.LANCZOS)
    icon.save(ICON_OUT, format="PNG", optimize=True)
    print(f"wrote {ICON_OUT.relative_to(ROOT)} ({ICON_OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
