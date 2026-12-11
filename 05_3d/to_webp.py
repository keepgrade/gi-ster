"""Convert rendered PNG frames to WebP for the homepage.
python 05_3d/to_webp.py            (from the repo root)
"""
import os, glob
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DST = os.path.join(HERE, "..", "04_design", "homepage", "frames")
for aspect in ("desktop", "mobile"):
    src = sorted(glob.glob(os.path.join(HERE, "renders", aspect, "f_*.png")))
    out = os.path.join(DST, aspect); os.makedirs(out, exist_ok=True)
    total = 0
    for f in src:
        im = Image.open(f).convert("RGBA")
        o = os.path.join(out, os.path.basename(f).replace(".png", ".webp"))
        im.save(o, "WEBP", quality=80, method=6, alpha_quality=90)
        total += os.path.getsize(o)
    print(aspect, len(src), "frames", round(total / 1e6, 1), "MB")
