#!/usr/bin/env python3
"""QA a rendered ad. Each run writes a new folder work/qa/pass_N (earlier passes are kept).

    python3 qa.py plan.json [VIDEO]

Produces in the pass folder:
  sheet_*.jpg       contact sheets: every 0.5s for the first 10s, every 1s after (look at these)
  zones_*.jpg       full-size frames with the safe-zone overlay at each layer's entrance
  report.md         loudness, gaps, transcript vs cut text, overlay durations, SFX counts, checklist
"""
import difflib
import glob
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ASSETS, event_time, ffprobe_duration, jp, load_plan, loudness, model_path  # noqa: E402

plan = load_plan(sys.argv[1])
video = sys.argv[2] if len(sys.argv) > 2 else jp(plan, plan.get("out", "out/final.mp4"))
work = os.path.join(plan["_dir"], "work")
qa_root = os.path.join(work, "qa"); os.makedirs(qa_root, exist_ok=True)
n = 1 + max([int(re.findall(r"\d+", os.path.basename(p))[0]) for p in glob.glob(os.path.join(qa_root, "pass_*"))] or [0])
P = os.path.join(qa_root, f"pass_{n}"); os.makedirs(P)
dur = ffprobe_duration(video)
R = [f"# QA pass {n}: {os.path.basename(video)}", "", f"- Duration: {dur:.2f}s"]


def grab(t, w=None):
    vf = f"scale={w}:-2" if w else "null"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", vf,
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(raw)).convert("RGB")


# contact sheets
times = [i * 0.5 for i in range(int(min(10, dur) / 0.5))] + [10 + i for i in range(int(max(0, dur - 10)))]
for si in range(0, len(times), 20):
    chunk = times[si:si + 20]
    sh = Image.new("RGB", (10 * 272, ((len(chunk) + 9) // 10) * 500), "white")
    d = ImageDraw.Draw(sh)
    for i, t in enumerate(chunk):
        x, y = (i % 10) * 272, (i // 10) * 500
        sh.paste(grab(t, 270), (x, y + 18)); d.text((x + 4, y + 2), f"{t:.1f}s", fill="black")
    sh.save(os.path.join(P, f"sheet_{si // 20 + 1}.jpg"), quality=85)

# safe-zone frames at each layer entrance
ov = Image.open(os.path.join(ASSETS, "overlays", "safezone_9x16_qa.png")).convert("RGBA")
words = json.load(open(os.path.join(work, "aroll.words.json")))
ws = [w["s"] for w in words]
ents, long_layers = [], []
for L in plan.get("layers", []):
    if L["type"] in ("clip", "image"):
        t0 = event_time({**L, "t": L["t0"]} if "t0" in L else L, ws)
        t1 = L.get("t1", t0 + L.get("dur", 0))
        ents.append(t0 + 0.35)
        if t1 - t0 > 5.0 and not L.get("allow_long"):
            long_layers.append(f"{L['file']} ({t1 - t0:.1f}s)")
for i, t in enumerate(sorted(ents)[:12]):
    f = grab(min(t, dur - 0.05)).convert("RGBA"); f.alpha_composite(ov)
    f.convert("RGB").resize((540, 960)).save(os.path.join(P, f"zones_{i + 1:02d}_{t:05.2f}s.jpg"), quality=85)

# loudness
I, TP = loudness(video)
R += [f"- Loudness: {I} LUFS (target -14), true peak {TP} dBTP (max -1)"]
mus, dlg = os.path.join(work, "stems", "music.wav"), os.path.join(work, "stems", "dialogue.wav")
if os.path.exists(mus) and os.path.exists(dlg):
    gap = loudness(dlg)[0] - loudness(mus)[0]
    R += [f"- Music bed sits {gap:.1f} dB under dialogue (target ~12-16 incl. ducking)"]

# gaps in speech (dialogue stem)
if os.path.exists(dlg):
    o = subprocess.run(["ffmpeg", "-nostats", "-i", dlg, "-af", "silencedetect=n=-35dB:d=0.35", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    gaps = [(float(a), float(b)) for a, b in re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", o)]
    gaps = [(e - d_, d_) for e, d_ in gaps if 0.5 < e - d_ and e < dur - 0.5]
    R += ["- Speech gaps > 0.35s: " + (", ".join(f"{s:.2f}s ({d_:.2f}s)" for s, d_ in gaps) or "none")]

# transcript of the render vs the cut text
from pywhispercpp.model import Model  # noqa: E402
wav = os.path.join(P, "final16k.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-ac", "1", "-ar", "16000", wav], check=True)
m = Model(model_path(work), language=plan.get("language", "en"), n_threads=os.cpu_count(), print_progress=False, print_realtime=False)
heard = " ".join(s.text.strip() for s in m.transcribe(wav))
os.remove(wav)
norm = lambda s: re.sub(r"[^a-z0-9$ ]", "", s.lower().replace("-", " ")).split()
expect = " ".join(c.get("text", "") for c in plan.get("cut", []))
miss, extra = [], []
for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, norm(expect), norm(heard)).get_opcodes():
    if op in ("delete", "replace"):
        miss.append(" ".join(norm(expect)[a1:a2]))
    if op in ("insert", "replace"):
        extra.append(" ".join(norm(heard)[b1:b2]))
R += ["", "## Words", f"- Heard: {heard}",
      "- In the cut text but not heard (check for clipped/dropped words; small spelling/number differences are fine): "
      + ("; ".join(miss) or "none"),
      "- Heard but not in the cut text (doubled words at cuts?): " + ("; ".join(extra) or "none")]

# overlays and SFX
R += ["", "## Rules",
      "- Overlays longer than 5s: " + (", ".join(long_layers) or "none")]
uses = {}
for e in plan.get("audio", {}).get("sfx", []):
    uses[e["sound"]] = uses.get(e["sound"], 0) + 1
R += ["- SFX used more than twice: " + (", ".join(k for k, v in uses.items() if v > 2) or "none")]
R += ["", "## Look at the images and tick these",
      "- [ ] First-frame text only if the prompt asked; correct style and timing",
      "- [ ] A visual within the first 10s; hook accentuated; transition into the body",
      "- [ ] Face, captions and elements in their zones; nothing in the red dead zones; overlays clear of the side buttons",
      "- [ ] Every caption readable (white coats and walls!); no ghosting where captions and overlays cross-fade",
      "- [ ] Every hero beat has a visual that acts out the line; full-screen cards without the speaker <= 3s",
      "- [ ] No typos in any on-screen text", "- [ ] Palette and polish match the audience"]
open(os.path.join(P, "report.md"), "w").write("\n".join(R) + "\n")
print("\n".join(R))
print("\nimages:", P)
