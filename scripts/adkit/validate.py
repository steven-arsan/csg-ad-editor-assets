#!/usr/bin/env python3
"""Check plan.json before rendering. Catches broken references and rule breaks while they are cheap to fix.

    python3 validate.py plan.json

Exit code 1 if there are ERRORS. Read every WARNING and either fix it or consciously accept it.
"""
import collections
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ASSETS, event_time, ffprobe_duration, jp, layer_start, load_plan  # noqa: E402

plan = load_plan(sys.argv[1])
work = os.path.join(plan["_dir"], "work")
E, W = [], []
err, warn = E.append, W.append


def exists(rel, what):
    p = jp(plan, rel)
    if not os.path.exists(p):
        err(f"{what}: file not found: {rel}")
        return None
    return p


# sources and cut
dur_src = {}
for k, rel in plan.get("sources", {}).items():
    p = exists(rel, f"source {k}")
    if p:
        dur_src[k] = ffprobe_duration(p)
faces = plan.get("framing", {}).get("face", {})
total = 0.0
for i, c in enumerate(plan.get("cut", [])):
    tag = f"cut[{i}] '{c.get('text', '')[:30]}'"
    if c["src"] not in plan.get("sources", {}):
        err(f"{tag}: unknown source {c['src']}"); continue
    if c["out"] <= c["in"]:
        err(f"{tag}: out <= in")
    if c["src"] in dur_src and c["out"] > dur_src[c["src"]] + 0.01:
        err(f"{tag}: out {c['out']} is past the end of {c['src']} ({dur_src[c['src']]:.2f}s)")
    if c["out"] - c["in"] < 0.25:
        warn(f"{tag}: very short segment ({c['out'] - c['in']:.2f}s)")
    if not c.get("text"):
        warn(f"{tag}: no 'text' (QA compares the render against it)")
    total += c["out"] - c["in"]
for k in {c["src"] for c in plan.get("cut", [])}:
    if k not in faces:
        warn(f"framing.face has no position for {k}: crop will be centred (run framing.py)")
if not plan.get("cut"):
    err("plan has no cut")

# timing context from the A-roll if it exists
words_p = os.path.join(work, "aroll.words.json")
ws = [w["s"] for w in json.load(open(words_p))] if os.path.exists(words_p) else None
aroll = os.path.join(work, "aroll.mov")
TOTAL = ffprobe_duration(aroll) if os.path.exists(aroll) else total
if ws is None:
    warn("work/aroll.words.json missing: run cut.py then transcribe.py work/aroll.mov; word-based times not checked")


def when(ev, tag):
    if "w" in ev and ws is not None and not (0 <= int(ev["w"]) < len(ws)):
        err(f"{tag}: word index {ev['w']} out of range (0-{len(ws) - 1})"); return None
    if "w" in ev and ws is None:
        return None
    t = event_time(ev, ws or [])
    if not (-0.01 <= t <= TOTAL + 0.01):
        err(f"{tag}: time {t:.2f}s is outside the ad (0-{TOTAL:.2f}s)")
    return t


# captions
C = plan.get("captions")
if C:
    prev = -1
    for i, ch in enumerate(C.get("chunks", [])):
        if ws is not None and not (0 <= ch["w"] < len(ws)):
            err(f"captions.chunks[{i}]: word index {ch['w']} out of range")
        if ch["w"] <= prev:
            err(f"captions.chunks[{i}]: word index {ch['w']} not after the previous chunk ({prev})")
        prev = ch["w"]
        t = ch["text"]
        if t.count("[s]") != t.count("[/s]") or t.count("[n]") != t.count("[/n]"):
            err(f"captions.chunks[{i}]: unbalanced [s]/[n] markup: {t}")
        if t != "-" and len(t.replace("[s]", "").replace("[/s]", "").replace("[n]", "").replace("[/n]", "")) > 32:
            warn(f"captions.chunks[{i}]: long caption ({t}); may wrap to more than 2 lines")
    if not os.path.exists(os.path.join(work, "captions.ass")):
        warn("work/captions.ass not built yet (run captions.py)")
else:
    warn("no captions in the plan")

# audio
A = plan.get("audio", {})
if not A.get("music"):
    err("no music: every ad needs music")
else:
    exists(A["music"]["file"], "music")
    g = A["music"].get("gap_db", 16)
    if not 12 <= g <= 20:
        warn(f"music gap_db {g} is outside the usual 12-20 range")
kit = {s["id"]: s for s in json.load(open(os.path.join(ASSETS, "sfx", "kit", "sounds.json")))["sounds"]}
uses = collections.Counter()
hits = []
for i, ev in enumerate(A.get("sfx", [])):
    snd, tag = ev["sound"], f"sfx[{i}] {ev['sound']}"
    if snd.startswith("kit:"):
        sid = snd.split("/")[-1]
        if sid not in kit:
            err(f"{tag}: not in sfx/kit/sounds.json"); continue
    elif snd.startswith("csg:"):
        if not os.path.exists(os.path.join(ASSETS, "sfx", snd[4:])):
            err(f"{tag}: not in assets/sfx/"); continue
    else:
        exists(snd, tag)
    uses[snd] += 1
    t = when(ev, tag)
    if t is not None:
        hits.append(t)
for s, n in uses.items():
    if n > 2:
        err(f"SFX {s} used {n} times (max 2)")
hits.sort()
for a, b in zip(hits, hits[1:]):
    if b - a < 0.06:
        warn(f"two SFX hit within {int((b - a) * 1000)} ms at {a:.2f}s: intentional layering?")

# layers
full_spans = []
for i, L in enumerate(plan.get("layers", [])):
    tag = f"layers[{i}] {L['type']} {L.get('file', '')}"
    if L["type"] in ("clip", "image", "python"):
        exists(L["file"], tag)
    if L["type"] in ("clip", "image"):
        if "t0" not in L and "at_w" not in L:
            err(f"{tag}: needs t0 or at_w"); continue
        if "at_w" in L and "t0" not in L and (ws is None or not 0 <= int(L["at_w"]) < len(ws)):
            (err if ws is not None else warn)(f"{tag}: at_w {L['at_w']} can't be checked/out of range"); continue
        t0 = layer_start(L, ws)
        if not (-0.01 <= t0 <= TOTAL + 0.01):
            err(f"{tag}: starts at {t0:.2f}s, outside the ad"); continue
        t1 = L.get("t1", t0 + L.get("dur", 0))
        if t1 <= t0:
            err(f"{tag}: ends before it starts"); continue
        if t1 > TOTAL + 0.01:
            err(f"{tag}: ends at {t1:.2f}s, after the ad ({TOTAL:.2f}s)")
        if t1 - t0 > 5.0 and not L.get("allow_long"):
            warn(f"{tag}: on screen {t1 - t0:.1f}s (max 5s; set allow_long to accept)")
        if L["type"] == "clip" and L.get("mode", "full") == "full":
            full_spans.append((t0, t1, tag))
            if t1 - t0 > 2.2 and not L.get("allow_long"):
                warn(f"{tag}: full-screen cutaway {t1 - t0:.1f}s without the speaker (max ~2s)")
        if L["type"] == "clip":
            p = jp(plan, L["file"])
            if os.path.exists(p):
                cl = ffprobe_duration(p)
                need = (t1 - t0) * L.get("speed", 1.0) + L.get("start", 0.0)
                if need > cl + 0.05:
                    warn(f"{tag}: needs {need:.2f}s of footage but the clip is {cl:.2f}s (last frame will hold)")
        # placement (box clips and images): elements zone x 96-860, clear of the dead zones
        if L["type"] == "image" or L.get("mode") == "box":
            b = L.get("box", L)
            cx, cy, w = b.get("cx", 540), b.get("cy", 1290), b.get("w", 820)
            h = w  # unknown aspect without opening the file; check the extremes conservatively
            if L["type"] == "image" and os.path.exists(jp(plan, L["file"])):
                from PIL import Image
                im = Image.open(jp(plan, L["file"])); h = w * im.height / im.width
            elif L["type"] == "clip" and os.path.exists(jp(plan, L["file"])):
                o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                    "-of", "csv=p=0", jp(plan, L["file"])], capture_output=True, text=True).stdout.split(",")
                h = w * int(o[1]) / int(o[0])
            x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
            if y0 < 290 or y1 > 1630:
                warn(f"{tag}: spans y {y0:.0f}-{y1:.0f}, into a dead zone (keep 290-1630)")
            if x1 > 860 and y1 > 1075 and not L.get("allow_side"):
                warn(f"{tag}: right edge x {x1:.0f} reaches the side-button column (x > 860) in the lower half")
full_spans.sort()
if len(full_spans) > 2:
    warn(f"{len(full_spans)} full-screen cutaways (max 2 per ad: the speaker is the ad)")
off = sum(b - a for a, b, _ in full_spans)
if TOTAL and off / TOTAL > 0.25:
    warn(f"speaker is off screen {off:.1f}s = {100 * off / TOTAL:.0f}% of the ad (keep her on screen >= 75%)")
for (a0, a1, ta), (b0, b1, tb) in zip(full_spans, full_spans[1:]):
    if b0 < a1 - 0.05:
        warn(f"full-screen clips overlap: {ta} and {tb}")

print(f"Plan: {plan.get('name', '')}  | cut {total:.2f}s | {len(plan.get('layers', []))} layers | {len(A.get('sfx', []))} SFX")
for e in E:
    print("ERROR  ", e)
for w in W:
    print("WARNING", w)
print("OK, no errors" if not E else f"{len(E)} error(s)")
sys.exit(1 if E else 0)
