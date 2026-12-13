#!/usr/bin/env python3
"""Generate clean Microsoft Store MSIX visual PNG assets for Xiexie VPN."""
import os
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WINCLIENT_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(WINCLIENT_DIR)
ASSETS_DIR = os.path.join(SCRIPT_DIR, "Assets")

CANDIDATE_SOURCES = [
    os.path.join(REPO_ROOT, "mac", "favicon.icns"),
    os.path.join(REPO_ROOT, "frontend", "en", "cn", "apple-touch-icon.png"),
    os.path.join(WINCLIENT_DIR, "favicon.ico"),
]

TARGET_ASSETS = {
    "Square44x44Logo.png": (44, 44, 0.86),
    "StoreLogo.png": (50, 50, 0.84),
    "Square150x150Logo.png": (150, 150, 0.72),
    "Wide310x150Logo.png": (310, 150, 0.68),
}


def load_source_logo():
    for candidate in CANDIDATE_SOURCES:
        if os.path.exists(candidate):
            img = Image.open(candidate).convert("RGBA")
            alpha = img.getchannel("A")
            bbox = alpha.point(lambda p: 255 if p > 8 else 0).getbbox()
            if bbox:
                img = img.crop(bbox)
            return img, candidate
    raise FileNotFoundError("No source logo found for MSIX asset generation.")


def render_centered_png(logo_img, width, height, fill_ratio):
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    max_w = max(1, int(round(width * fill_ratio)))
    max_h = max(1, int(round(height * fill_ratio)))
    scale = min(max_w / logo_img.width, max_h / logo_img.height)
    new_w = max(1, int(round(logo_img.width * scale)))
    new_h = max(1, int(round(logo_img.height * scale)))
    resized = logo_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    offset_x = (width - new_w) // 2
    offset_y = (height - new_h) // 2
    canvas.alpha_composite(resized, (offset_x, offset_y))
    return canvas


def main():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    logo, src = load_source_logo()
    print(f"Source logo: {src} ({logo.width}x{logo.height})")
    for filename, (w, h, ratio) in TARGET_ASSETS.items():
        out_path = os.path.join(ASSETS_DIR, filename)
        img = render_centered_png(logo, w, h, ratio)
        img.save(out_path, format="PNG", optimize=True)
        print(f"Generated {out_path} ({w}x{h})")


if __name__ == "__main__":
    main()
