#!/usr/bin/env python3
"""Assemble the A-roll (talking-head cut) from plan["cut"].

    python3 cut.py plan.json

Each cut item: {"src": "S1", "in": 30.67, "out": 31.55, "scale": 118, "text": "Medspa owners,"}
  in/out  : seconds in the RAW source (include 2-4 frames of handle around the words)
  scale   : zoom in %, 100 = the speaker crop fills the 9:16 frame at full source height.
            Use a base (e.g. 118) and alternate punch-ins (e.g. 130) so jump cuts read as intentional.
plan["framing"]: {"face": {"S1": [cx, eye_y], ...}, "eye_target": 690}
  face  : speaker position as fractions of the source frame (read it off framing.py's sheet)
  eye_target : where the eyes should land on the 1080x1920 canvas (face zone is y 332-917)
plan["grade"] (optional): ffmpeg filter string for a light correction.

Writes work/aroll.mov (1080x1920, PCM audio) and work/timeline.json (cut items + output t0/t1).
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HT, WD, jp, load_plan  # noqa: E402

plan = load_plan(sys.argv[1])
fps = plan["fps"]
work = os.path.join(plan["_dir"], "work")
os.makedirs(work, exist_ok=True)
fr = plan.get("framing", {})
faces = fr.get("face", {})
eye_target = fr.get("eye_target", 690)
grade = plan.get("grade", "")


def dims(src):
    """Display dimensions after rotation metadata is applied."""
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:stream_side_data=rotation:stream_tags=rotate", "-of", "json", src],
                       capture_output=True, text=True).stdout
    s = json.loads(o)["streams"][0]
    w, h = s["width"], s["height"]
    rot = 0
    for sd in s.get("side_data_list", []):
        rot = int(sd.get("rotation", 0) or 0)
    rot = rot or int(s.get("tags", {}).get("rotate", 0) or 0)
    return (h, w) if abs(rot) in (90, 270) else (w, h)


srcs = sorted({c["src"] for c in plan["cut"]})
sizes = {k: dims(jp(plan, plan["sources"][k])) for k in srcs}
segdir = os.path.join(work, "cut_segments"); os.makedirs(segdir, exist_ok=True)
# One small ffmpeg job per segment (fast input seek, low memory even for 4K), then a lossless join.
t, timeline, listing = 0.0, [], []
for n, c in enumerate(plan["cut"]):
    k = c["src"]
    sw, sh = sizes[k]
    z = c.get("scale", fr.get("base_scale", 100)) / 100.0
    cx, ey = faces.get(k, [0.5, 0.38])
    ch = min(sh, sw * 16 / 9) / z            # crop height in source px
    cw = ch * 9 / 16
    x = min(max(cx * sw - cw / 2, 0), sw - cw)
    y = min(max(ey * sh - eye_target / HT * ch, 0), sh - ch)
    cw_i, ch_i, x_i, y_i = int(cw) // 2 * 2, int(ch) // 2 * 2, int(x), int(y)
    nf = max(1, round((c["out"] - c["in"]) * fps))   # whole frames, so the timeline never drifts
    dur = nf / fps
    seg = os.path.join(segdir, f"{n:03d}.mov")
    vf = f"crop={cw_i}:{ch_i}:{x_i}:{y_i},scale={WD}:{HT}:flags=lanczos,{grade + ',' if grade else ''}setsar=1,fps={fps}"
    af = (f"aresample=48000,apad,atrim=0:{dur:.6f},afade=t=in:d=0.012,"
          f"afade=t=out:st={max(0, dur - 0.015):.4f}:d=0.015")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{c['in']:.3f}", "-t", f"{dur + 0.2:.3f}", "-i", jp(plan, plan["sources"][k]),
                    "-vf", vf, "-af", af, "-frames:v", str(nf), "-ac", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                    "-r", str(fps), "-c:a", "pcm_s16le", "-threads", "2", seg], check=True)
    listing.append(f"file '{seg}'")
    timeline.append({**c, "t0": round(t, 3), "t1": round(t + dur, 3)})
    t += dur
lst = os.path.join(segdir, "list.txt"); open(lst, "w").write("\n".join(listing) + "\n")
out = os.path.join(work, "aroll.mov")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], check=True)
json.dump(timeline, open(os.path.join(work, "timeline.json"), "w"), indent=1)
for c in timeline:
    print(f"{c['src']} {c['t0']:6.2f}-{c['t1']:6.2f}  {c.get('text', '')}")
print(f"A-roll {t:.2f}s -> {out}")
print("Next: python3 transcribe.py work/aroll.mov  (word timings for captions/SFX)")
