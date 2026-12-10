"""Generate an ultra-simple, instantly recognizable Google-inspired multi-resolution icon for Voice Eval Lab.

Design: Clean crisp white squircle tile with subtle hairline border + 4 bold Google-palette
audio waveform bars (Blue, Red, Yellow, Green) forming an iconic voice-pulse silhouette.
High contrast and unmistakably legible at 16px taskbar, 32px desktop, and 256px Explorer sizes.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def render_icon(size: int = 512) -> Image.Image:
    # Supersample 2x for crisp anti-aliased vector-like curves
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Clean white squircle badge with subtle light-gray outline so it pops on BOTH white & dark backgrounds
    margin = int(s * 0.05)
    radius = int(s * 0.24)
    draw.rounded_rectangle(
        [margin, margin, s - margin, s - margin],
        radius=radius,
        fill=(255, 255, 255, 255),
        outline=(218, 220, 224, 255),
        width=max(2, int(s * 0.022)),
    )

    # 4 bold, high-contrast Google brand palette voice bars — ultra-simple & unmistakable even at 16x16!
    bars = [
        (0.32, (66, 133, 244, 255)),   # Google Blue (#4285F4)
        (0.62, (234, 67, 53, 255)),    # Google Red (#EA4335)
        (0.48, (251, 188, 4, 255)),    # Google Yellow (#FBBC04)
        (0.28, (52, 168, 83, 255)),    # Google Green (#34A853)
    ]

    bar_w = int(s * 0.135)
    gap = int(s * 0.062)
    total_w = len(bars) * bar_w + (len(bars) - 1) * gap
    x0 = (s - total_w) // 2
    cy = int(s * 0.50)

    for i, (h_frac, color) in enumerate(bars):
        bh = int(s * h_frac)
        x = x0 + i * (bar_w + gap)
        y1 = cy - bh // 2
        y2 = cy + bh // 2
        draw.rounded_rectangle([x, y1, x + bar_w, y2], radius=bar_w // 2, fill=color)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    base = render_icon(512)
    png_path = ASSETS / "voice_eval_lab.png"
    ico_path = ASSETS / "voice_eval_lab.ico"
    icns_path = ASSETS / "voice_eval_lab.icns"
    base.save(png_path, format="PNG")
    # Build explicit crisp downscaled frames for every standard Windows ICO size
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [render_icon(sz) for sz in ico_sizes]
    frames[-1].save(
        ico_path,
        format="ICO",
        append_images=frames[:-1],
    )
    # Build native macOS .icns (Retina 512x512 + scaled iconset)
    base.save(icns_path, format="ICNS", sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512)])
    mac_res = ROOT / "scripts" / "macos" / "VoiceEvalLab.app" / "Contents" / "Resources"
    mac_res.mkdir(parents=True, exist_ok=True)
    (mac_res / "VoiceEvalLab.icns").write_bytes(icns_path.read_bytes())
    print(f"Generated {ico_path} ({ico_path.stat().st_size} B), {icns_path} ({icns_path.stat().st_size} B), and {png_path}")


if __name__ == "__main__":
    main()
