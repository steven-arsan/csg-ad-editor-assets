#!/usr/bin/env python3
"""Grab one frame per source with a 10% grid so the speaker's face position can be read off.

    python3 framing.py plan.json [--t 2.0] [--out work/framing.jpg]

Look at the sheet and write each source's face position into plan["framing"]["face"]
as [cx, eye_y] fractions of the source frame (e.g. "S1": [0.47, 0.41]).
"""
import argparse
import os
import subprocess
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ffprobe_duration, jp, load_plan  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("plan")
ap.add_argument("--t", type=float, default=2.0)
ap.add_argument("--out", default="work/framing.jpg")
a = ap.parse_args()
plan = load_plan(a.plan)
tiles = []
for key, rel in plan["sources"].items():
    src = jp(plan, rel)
    tmp = os.path.join(plan["_dir"], "work", f"_frame_{key}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(a.t, ffprobe_duration(src) / 2)), "-i", src, "-frames:v", "1", tmp], check=True)
    im = Image.open(tmp).convert("RGB")
    im.thumbnail((900, 900))
    d = ImageDraw.Draw(im)
    for i in range(1, 10):
        x, y = im.width * i / 10, im.height * i / 10
        d.line([(x, 0), (x, im.height)], fill=(255, 0, 0), width=1)
        d.line([(0, y), (im.width, y)], fill=(255, 0, 0), width=1)
        d.text((x + 2, 2), f".{i}", fill=(255, 255, 0))
        d.text((2, y + 2), f".{i}", fill=(255, 255, 0))
    d.text((8, im.height - 20), key, fill=(255, 255, 255))
    tiles.append(im)
W = sum(t.width for t in tiles) + 10 * (len(tiles) - 1)
sheet = Image.new("RGB", (W, max(t.height for t in tiles)), "white")
x = 0
for t in tiles:
    sheet.paste(t, (x, 0)); x += t.width + 10
out = os.path.join(plan["_dir"], a.out)
sheet.save(out)
print(out)
