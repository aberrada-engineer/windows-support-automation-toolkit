#!/usr/bin/env python3
"""Génère l'icône multi-résolution gui/assets/icon.ico via Pillow."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT_PATH = Path(__file__).resolve().parent / "assets" / "icon.ico"
SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def generate_icon(output: Path = OUT_PATH) -> Path:
    """Dessine un bouclier/terminal sombre accentué cyan #00D4FF."""
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Fond arrondi bleu nuit
    draw.rounded_rectangle(
        (12, 12, size - 12, size - 12),
        radius=48,
        fill=(13, 17, 23, 255),
        outline=(0, 212, 255, 255),
        width=10,
    )

    # Glyphe chevron terminal ">_"
    draw.line([(66, 86), (118, 128), (66, 170)], fill=(0, 212, 255, 255), width=20, joint="curve")
    draw.line([(134, 170), (190, 170)], fill=(63, 185, 80, 255), width=20)

    output.parent.mkdir(parents=True, exist_ok=True)
    img.save(output, format="ICO", sizes=SIZES)
    return output


if __name__ == "__main__":
    path = generate_icon()
    print(f"Icône générée : {path}")
