"""Draw design/logo.svg as a multi-size favicon.ico for the server's /favicon.ico.

Pillow can't read SVG, so this redraws the logo's shapes from the same numbers
(a 32-unit square). Run it after changing logo.svg:

    uv run --no-project --with pillow python design/make_favicon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "src" / "summarizer_mcp" / "static" / "favicon.ico"
SIZES = [16, 32, 48]
SCALE = 16  # draw at 512px, then shrink, for smooth edges


def logo(px: int) -> Image.Image:
    s = px / 32
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def circle(r: float, fill: str) -> None:
        d.ellipse(
            (16 * s - r * s, 16 * s - r * s, 16 * s + r * s, 16 * s + r * s), fill=fill
        )

    def line(x1: float, x2: float, y: float) -> None:
        w = 3.4 * s
        d.line((x1 * s, y * s, x2 * s, y * s), fill="#ffffff", width=round(w))
        for x in (x1, x2):  # round caps
            d.ellipse(
                (x * s - w / 2, y * s - w / 2, x * s + w / 2, y * s + w / 2),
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


if __name__ == "__main__":
    main()
