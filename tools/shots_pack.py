"""يحوّل لقطات PNG إلى WebP خفيفة داخل static/img/shots. الاستخدام: python3 tools/shots_pack.py src_dir"""
import os, sys
from PIL import Image
src = sys.argv[1]; dst = os.path.join(os.path.dirname(__file__), "..", "static", "img", "shots")
for f in sorted(os.listdir(src)):
    if not f.endswith(".png") or f.startswith(("landing", "login")): continue
    im = Image.open(os.path.join(src, f)).convert("RGB")
    W = 390 * 2 if f.startswith("m-") else 1400
    if im.width > W: im = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
    out = os.path.join(dst, f[:-4] + ".webp"); im.save(out, quality=80, method=6)
    print(f, im.size, os.path.getsize(out) // 1024, "KB")
