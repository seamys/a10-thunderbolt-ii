"""Turn the raw Blender outputs into web assets for the A-10 site.
usage: python3 -I build_assets.py <raw dir: stills/ turntable/ drawing/> <site dir>"""
import shutil
import sys
from pathlib import Path

from PIL import Image

raw, site = Path(sys.argv[1]), Path(sys.argv[2])
img = site / "img"
for d in ("stills", "drawing", "tt/1920", "tt/960"):
    (img / d).mkdir(parents=True, exist_ok=True)


def resized(src, dst, width, q):
    im = Image.open(src).convert("RGB")
    h = round(im.height * width / im.width)
    im.resize((width, h), Image.LANCZOS).save(dst, "WEBP", quality=q, method=6)


for name in ("gun", "cockpit", "intake", "tail", "gear", "wing", "underside", "exhaust",
             "loadout-port", "loadout-starboard"):
    s = raw / "stills" / f"{name}.webp"
    if s.exists():
        shutil.copy2(s, img / "stills" / f"{name}.webp")
        resized(s, img / "stills" / f"{name}-1200.webp", 1200, 82)
for name, w in (("hero", 1600), ("plan", 1400)):
    s = raw / "stills" / f"{name}.webp"
    if s.exists():
        shutil.copy2(s, img / "stills" / f"{name}.webp")
        resized(s, img / "stills" / f"{name}-{w}.webp", w, 82)
for name in ("top", "side", "front"):
    s = raw / "drawing" / f"{name}.png"
    if s.exists():
        im = Image.open(s).convert("RGBA")
        # keep only coverage: pure ink colour + alpha, so the paper colour comes from CSS
        a = im.getchannel("A")
        ink = Image.new("RGBA", im.size, (21, 21, 21, 255))
        ink.putalpha(a)
        ink.save(img / "drawing" / f"{name}.webp", "WEBP", lossless=True, method=6)
n = 0
for f in sorted((raw / "turntable").glob("f_*.webp")):
    shutil.copy2(f, img / "tt" / "1920" / f.name)
    resized(f, img / "tt" / "960" / f.name, 960, 78)
    n += 1
print("turntable frames:", n)
