#!/usr/bin/env python3
"""Generate synthetic JPEG cards and a hash manifest for the public demo flow."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1280
HEIGHT = 800
BACKGROUND = (245, 242, 234)
CAPTURE_START = datetime(2026, 1, 17, 9, 0, 0)


@dataclass(frozen=True)
class CardSpec:
    filename: str
    title: str
    subtitle: str
    accent: tuple[int, int, int]
    shape: str
    minute_offset: int


CARDS = (
    CardSpec(
        "01-arrival.jpg", "ARRIVAL", "Synthetic demo card 01", (43, 113, 166), "door", 0
    ),
    CardSpec(
        "02-notes.jpg", "NOTES", "Synthetic demo card 02", (230, 126, 34), "book", 8
    ),
    CardSpec(
        "03-coffee.jpg", "COFFEE", "Synthetic demo card 03", (128, 80, 54), "cup", 17
    ),
    CardSpec(
        "04-focus.jpg", "FOCUS", "Synthetic demo card 04", (77, 135, 92), "screen", 31
    ),
    CardSpec(
        "05-break.jpg", "BREAK", "Synthetic demo card 05", (161, 92, 147), "sun", 46
    ),
    CardSpec(
        "06-review.jpg", "REVIEW", "Synthetic demo card 06", (50, 104, 148), "check", 64
    ),
    CardSpec(
        "07-summary.jpg",
        "SUMMARY",
        "Synthetic demo card 07",
        (183, 94, 66),
        "cards",
        78,
    ),
    CardSpec(
        "08-finish.jpg", "FINISH", "Synthetic demo card 08", (70, 128, 104), "flag", 95
    ),
)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _draw_icon(draw: ImageDraw.ImageDraw, spec: CardSpec) -> None:
    x0, y0, x1, y1 = 750, 170, 1110, 530
    color = spec.accent
    white = (255, 255, 255)
    if spec.shape == "door":
        draw.rounded_rectangle((820, 160, 1040, 560), radius=18, fill=color)
        draw.ellipse((990, 340, 1015, 365), fill=white)
    elif spec.shape == "book":
        draw.rounded_rectangle((760, 220, 940, 520), radius=20, fill=color)
        draw.rounded_rectangle((940, 220, 1120, 520), radius=20, fill=color)
        draw.line((940, 235, 940, 505), fill=white, width=8)
    elif spec.shape == "cup":
        draw.rounded_rectangle((790, 260, 1040, 500), radius=30, fill=color)
        draw.arc((975, 300, 1140, 470), start=275, end=85, fill=color, width=28)
        draw.arc((820, 140, 900, 290), start=110, end=250, fill=color, width=10)
        draw.arc((930, 130, 1010, 280), start=110, end=250, fill=color, width=10)
    elif spec.shape == "screen":
        draw.rounded_rectangle((750, 180, 1120, 470), radius=24, fill=color)
        draw.rectangle((900, 470, 970, 550), fill=color)
        draw.rounded_rectangle((820, 545, 1050, 575), radius=12, fill=color)
        draw.line((815, 260, 1055, 260), fill=white, width=12)
        draw.line((815, 315, 990, 315), fill=white, width=12)
    elif spec.shape == "sun":
        draw.ellipse((830, 220, 1050, 440), fill=color)
        for start, end in (
            ((940, 145), (940, 195)),
            ((940, 465), (940, 515)),
            ((755, 330), (805, 330)),
            ((1075, 330), (1125, 330)),
        ):
            draw.line((*start, *end), fill=color, width=18)
    elif spec.shape == "check":
        draw.rounded_rectangle(
            (770, 180, 1090, 540), radius=30, outline=color, width=24
        )
        draw.line((825, 365, 910, 445, 1045, 270), fill=color, width=34, joint="curve")
    elif spec.shape == "cards":
        draw.rounded_rectangle((750, 235, 960, 510), radius=24, fill=color)
        draw.rounded_rectangle((920, 175, 1130, 450), radius=24, fill=color)
        draw.line((790, 315, 910, 315), fill=white, width=10)
        draw.line((960, 255, 1080, 255), fill=white, width=10)
    elif spec.shape == "flag":
        draw.line((815, 160, 815, 560), fill=color, width=24)
        draw.polygon(((825, 175), (1110, 250), (825, 350)), fill=color)
    else:  # pragma: no cover - specs are closed above
        draw.rounded_rectangle((x0, y0, x1, y1), radius=32, fill=color)


def render_card(spec: CardSpec, output_path: Path) -> dict[str, object]:
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (55, 55, WIDTH - 55, HEIGHT - 55), radius=38, outline=spec.accent, width=12
    )
    draw.text((115, 175), spec.title, fill=spec.accent, font=_font(76))
    draw.text((120, 300), spec.subtitle, fill=(45, 45, 45), font=_font(30))
    draw.text(
        (120, 620),
        "MEMOLENS / GENERATED / NO PRIVATE DATA",
        fill=(85, 85, 85),
        font=_font(22),
    )
    _draw_icon(draw, spec)

    captured_at = CAPTURE_START + timedelta(minutes=spec.minute_offset)
    exif = Image.Exif()
    exif[306] = captured_at.strftime("%Y:%m:%d %H:%M:%S")
    exif[36867] = captured_at.strftime("%Y:%m:%d %H:%M:%S")
    exif[36868] = captured_at.strftime("%Y:%m:%d %H:%M:%S")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(
        output_path,
        format="JPEG",
        quality=90,
        optimize=False,
        progressive=False,
        exif=exif,
    )
    digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
    return {
        "filename": spec.filename,
        "sha256": digest,
        "width": WIDTH,
        "height": HEIGHT,
        "captured_at": captured_at.isoformat(),
        "synthetic": True,
        "contains_private_data": False,
    }


def generate(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    assets = [render_card(spec, output_dir / spec.filename) for spec in CARDS]
    manifest = {
        "schema_version": "1.0",
        "generator": "scripts/generate_public_demo_assets.py",
        "purpose": "MemoLens public workflow demonstration",
        "provenance": (
            "programmatically generated geometric cards; "
            "no captured people, places, or private media"
        ),
        "semantic_limit": "Mock mode validates the pipeline only and does not understand these pixels",
        "assets": assets,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "demo_assets" / "public",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest_path = generate(args.output_dir.resolve())
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(f"generated={len(manifest['assets'])} manifest={manifest_path}")


if __name__ == "__main__":
    main()
