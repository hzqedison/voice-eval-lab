"""Generate crisp multi-resolution Google Material 3 style icon for Voice Eval Lab."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def render_icon(size: int = 512) -> Image.Image:
    # Supersample at 4x for silky anti-aliased edges
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer Google Blue (#1A73E8) rounded squircle container
    margin = int(s * 0.06)
    radius = int(s * 0.23)
    draw.rounded_rectangle(
        [margin, margin, s - margin, s - margin],
        radius=radius,
        fill=(26, 115, 232, 255),
    )

    # Minimalist 5-bar symmetrical voice equalizer waveform (Google Material 3 clean geometry)
    heights = [0.24, 0.44, 0.60, 0.40, 0.24]
    bar_w = int(s * 0.088)
    gap = int(s * 0.056)
    total_w = len(heights) * bar_w + (len(heights) - 1) * gap
    x0 = (s - total_w) // 2
    cy = int(s * 0.50)

    for i, h_frac in enumerate(heights):
        bh = int(s * h_frac)
        x = x0 + i * (bar_w + gap)
        y1 = cy - bh // 2
        y2 = cy + bh // 2
        draw.rounded_rectangle([x, y1, x + bar_w, y2], radius=bar_w // 2, fill=(255, 255, 255, 255))

    # Crisp Google Green (#34A853) accent dot in lower-right corner
    dot_r = int(s * 0.088)
    dot_cx = int(s * 0.78)
    dot_cy = int(s * 0.78)
    halo = int(s * 0.028)
    draw.ellipse(
        [dot_cx - dot_r - halo, dot_cy - dot_r - halo, dot_cx + dot_r + halo, dot_cy + dot_r + halo],
        fill=(26, 115, 232, 255),
    )
    draw.ellipse(
        [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
        fill=(52, 168, 83, 255),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    base = render_icon(512)
    png_path = ASSETS / "voice_eval_lab.png"
    ico_path = ASSETS / "voice_eval_lab.ico"
    base.save(png_path, format="PNG")
    base.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated {ico_path} ({ico_path.stat().st_size} bytes) and {png_path}")


if __name__ == "__main__":
    main()
