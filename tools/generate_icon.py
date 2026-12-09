"""Erzeugt das Anwendungs-Icon (`assets/app_icon.png` und `assets/app_icon.ico`)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def generate_icons(assets_dir: Path) -> tuple[Path, Path]:
    assets_dir.mkdir(parents=True, exist_ok=True)
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Abgerundetes modernes App-Badge (tiefes Schieferblau)
    pad = 44
    draw.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=210,
        fill=(30, 41, 59, 255),
        outline=(51, 65, 85, 255),
        width=10,
    )

    # Dezenter Hintergrund-Akzent (hintere Mockup-Karte leicht versetzt)
    draw.rounded_rectangle(
        (292, 162, 796, 820),
        radius=42,
        fill=(148, 163, 184, 215),
    )

    # Vordere weiße Publikations-/Mockup-Karte
    card_x0, card_y0, card_x1, card_y1 = 230, 198, 744, 862
    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y1),
        radius=42,
        fill=(255, 255, 255, 255),
        outline=(226, 232, 240, 255),
        width=6,
    )

    # Die 4 charakteristischen ZQP-Farbbalken oben links auf dem Cover
    bars = [
        (94, 139, 138),   # Petrol
        (126, 154, 75),   # Olivgrün
        (125, 122, 117),  # Warmgrau
        (140, 29, 24),    # Dunkelrot
    ]
    bar_x = card_x0 + 56
    bar_y = card_y0 + 60
    bar_w = 22
    bar_h = 84
    bar_gap = 10
    for idx, color in enumerate(bars):
        bx = bar_x + idx * (bar_w + bar_gap)
        draw.rounded_rectangle(
            (bx, bar_y, bx + bar_w, bar_y + bar_h),
            radius=5,
            fill=(*color, 255),
        )

    # Stilisiertes Titel-Layout rechts neben/unter den Balken
    draw.rounded_rectangle(
        (card_x0 + 198, card_y0 + 78, card_x1 - 56, card_y0 + 104),
        radius=12,
        fill=(100, 116, 139, 255),
    )
    draw.rounded_rectangle(
        (card_x0 + 198, card_y0 + 118, card_x1 - 110, card_y0 + 138),
        radius=10,
        fill=(148, 163, 184, 255),
    )

    # Roter Haupttitel-Balken (wie bei ZQP-Ratgebern)
    draw.rounded_rectangle(
        (card_x0 + 56, card_y0 + 194, card_x1 - 76, card_y0 + 236),
        radius=16,
        fill=(140, 29, 24, 255),
    )
    draw.rounded_rectangle(
        (card_x0 + 56, card_y0 + 256, card_x1 - 150, card_y0 + 288),
        radius=14,
        fill=(71, 85, 105, 255),
    )

    # Runder Illustrations-/Grafik-Bereich unten auf dem Cover
    circle_box = (card_x0 + 82, card_y0 + 340, card_x1 - 82, card_y1 - 44)
    draw.ellipse(circle_box, fill=(232, 241, 240, 255), outline=(94, 139, 138, 255), width=8)

    # Kleines 1024-PNG-Badge unten rechts (Akzent-Kreis mit Export-Pfeil)
    badge_cx, badge_cy, badge_r = 794, 786, 126
    draw.ellipse(
        (badge_cx - badge_r, badge_cy - badge_r, badge_cx + badge_r, badge_cy + badge_r),
        fill=(30, 102, 245, 255),
        outline=(255, 255, 255, 255),
        width=14,
    )
    # Minimaler Pfeil nach unten-rechts / Export-Haken im Badge
    draw.rounded_rectangle(
        (badge_cx - 16, badge_cy - 56, badge_cx + 16, badge_cy + 26),
        radius=8,
        fill=(255, 255, 255, 255),
    )
    draw.polygon(
        [
            (badge_cx - 52, badge_cy + 6),
            (badge_cx + 52, badge_cy + 6),
            (badge_cx, badge_cy + 62),
        ],
        fill=(255, 255, 255, 255),
    )

    png_256 = img.resize((256, 256), resample=Image.Resampling.LANCZOS)
    png_path = assets_dir / "app_icon.png"
    ico_path = assets_dir / "app_icon.ico"
    png_256.save(png_path, format="PNG", optimize=True)
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return png_path, ico_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    png_out, ico_out = generate_icons(root / "assets")
    print("Generated:", png_out, ico_out)
