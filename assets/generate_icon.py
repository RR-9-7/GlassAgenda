"""Generate minimalist obsidian-crystal assets/glass_agenda.ico."""

from pathlib import Path
from PIL import Image, ImageDraw


def build_icon(out_path: Path) -> None:
    # Supersample 2x (512 -> 256) for razor-smooth antialiased edges
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    radius = 124
    pad = 24

    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((pad, pad, s - pad, s - pad), radius=radius, fill=255)

    # Refined dark obsidian glass diagonal gradient
    grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    px = grad.load()
    c1 = (42, 48, 62)
    c2 = (14, 17, 24)
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2.0 * (s - 1))
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            px[x, y] = (r, g, b, 255)

    img.paste(grad, (0, 0), mask)

    # Delicate inner specular glass border
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (pad + 6, pad + 6, s - pad - 6, s - pad - 6),
        radius=radius - 6,
        outline=(255, 255, 255, 110),
        width=8,
    )

    # Slender crisp luminous checkmark
    pts = [(152, 268), (226, 342), (366, 176)]
    draw.line(pts, fill=(244, 246, 250, 255), width=34, joint="curve")
    for cx, cy in pts:
        r = 17
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(244, 246, 250, 255))

    final = img.resize((256, 256), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(
        out_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    final.save(out_path.with_suffix(".png"), format="PNG")
    print(f"Generated obsidian-crystal icon: {out_path}")


if __name__ == "__main__":
    build_icon(Path(__file__).resolve().parent / "glass_agenda.ico")
