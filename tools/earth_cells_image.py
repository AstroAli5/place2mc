"""A picture of place2mc Earth cells side by side: each cell's map (place2mc_preview.png, made with --structures) in
its place on the Earth grid, with the borders between cells dashed. It shows that cells built one by one line up.

    python tools/earth_cells_image.py OUT.png CELL_FOLDER [CELL_FOLDER ...]
    (cell folders named as earthgrid.cell_id names them, e.g. c1716_m6056; made by place2mc.py --structures
    --grid-origin, as earth.py does)"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import earthgrid  # noqa: E402
import place2mc  # noqa: E402


def cell_of(name):
    return tuple(-int(v[1:]) if v.startswith("m") else int(v) for v in name[1:].split("_"))


def main():
    out, folders = sys.argv[1], [Path(f) for f in sys.argv[2:]]
    cells = {cell_of(f.name): f for f in folders}
    i0, j0 = min(c[0] for c in cells), min(c[1] for c in cells)
    cols, rows = max(c[0] for c in cells) - i0 + 1, max(c[1] for c in cells) - j0 + 1
    side, pad = earthgrid.CELL, place2mc.EARTH_PAD
    scale = 0.5
    s = int(side * scale)
    img = Image.new("RGB", (cols * s, rows * s), (20, 24, 32))
    for (i, j), folder in cells.items():
        preview = Image.open(folder / "place2mc_preview.png").convert("RGB")
        if preview.size[0] == side + 2 * pad:                    # built with its margin: the cell is the middle
            preview = preview.crop((pad, pad, pad + side, pad + side))
        img.paste(preview.resize((s, s), Image.LANCZOS), ((i - i0) * s, (j - j0) * s))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
    for k in range(1, cols):                                     # the borders, dashed
        for y in range(0, rows * s, 12):
            draw.line([(k * s, y), (k * s, y + 6)], fill=(255, 255, 255), width=2)
    for k in range(1, rows):
        for x in range(0, cols * s, 12):
            draw.line([(x, k * s), (x + 6, k * s)], fill=(255, 255, 255), width=2)
    for (i, j) in cells:
        x, y = (i - i0) * s + 8, (j - j0) * s + 6
        label = earthgrid.cell_id((i, j))
        draw.rectangle([x - 3, y - 2, x + draw.textlength(label, font=font) + 3, y + 15], fill=(20, 24, 32))
        draw.text((x, y), label, fill=(255, 255, 255), font=font)
    img.save(out, optimize=False)
    print(f"{out}: {cols} x {rows} cells, {img.size[0]} x {img.size[1]} pixels")


if __name__ == "__main__":
    main()
