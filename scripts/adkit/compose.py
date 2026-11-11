#!/usr/bin/env python3
"""Final render: A-roll + graphics layers + burned captions + mixed audio -> MP4.

    python3 compose.py plan.json                    # full render to plan["out"]
    python3 compose.py plan.json --stills 3,7.5,16  # preview frames (no captions) to work/stills/

Needs work/aroll.mov, work/aroll.words.json, work/timeline.json, work/captions.ass, work/mix.wav.

plan["layers"] (drawn in order, later = on top):
  {"type": "clip",  "file": "work/gen/calendar.mp4", "t0": 15.3, "t1": 18.6,   (or "at_w": word index + "dt" instead of t0)
       "mode": "full" | "box", "box": {"cx": 540, "cy": 1290, "w": 820, "radius": 36, "shadow": true},
       "start": 0.0, "speed": 1.0, "in": "fade" | "pop" | "slide" | "cut", "in_dur": 0.2, "out_dur": 0.15}
     Generated (e.g. Higgsfield) or B-roll video. "full" covers the frame (cutaway); "box" = a framed clip.
  {"type": "image", "file": "work/gen/house_cutout.png", "t0": 9.0, "t1": 12.0,
       "cx": 540, "cy": 1290, "w": 700, "anim": "pop" | "fade", "float": 6}
     Still or cut-out (transparent PNG), pops in, optional gentle float.
  {"type": "split", "t0": 8.0, "t1": 15.2, "bg": "#1E1A18", "eye_y": 1300, "clip": "work/gen/x.mp4", "image": "...",
       "in_dur": 0.2, "out_dur": 0.15}
     Split screen: a panel on the top half (y 0-960) and the speaker re-framed into the bottom half (eyes at eye_y).
     The panel is bg colour, optionally filled by a clip or image (cover). Draw UI for the panel in layers.py on top
     (keep panel content in y 290-930: the top 290 px is a dead zone). Put split layers FIRST in the list.
  {"type": "flash", "t": 7.7, "colour": "#FFFFFF", "peak": 0.85, "frames": 3}
  {"type": "python", "file": "work/layers.py"}
     Job-specific code graphics. The file gets these names injected: PLAN, WORDS, ws, TIMELINE, TOTAL, FPS,
     WD, HT, PAL (plan palette as RGB tuples) and everything from gfxlib. It must define LAYERS = [fn(frame, t), ...].
"""
import json
import os
import runpy
import subprocess
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfxlib  # noqa: E402
from common import HT, WD, event_time, ffprobe_duration, hex_rgb, jp, layer_start, load_plan  # noqa: E402
from gfxlib import ease_in, ease_out, place, pop_alpha, prog, rounded  # noqa: E402

plan = load_plan(sys.argv[1])
FPS = plan["fps"]
work = os.path.join(plan["_dir"], "work")
aroll = os.path.join(work, "aroll.mov")
TOTAL = plan.get("duration") or ffprobe_duration(aroll)
WORDS = json.load(open(os.path.join(work, "aroll.words.json")))
ws = [w["s"] for w in WORDS]
TIMELINE = json.load(open(os.path.join(work, "timeline.json")))
PAL = {k: hex_rgb(v) for k, v in plan.get("palette", {}).items()}


class ClipLayer:
    def __init__(self, L):
        self.L = L
        self.t0 = layer_start(L, ws)
        self.t1 = L["t1"] if "t1" in L else self.t0 + L["dur"]
        self.mode = L.get("mode", "full")
        b = L.get("box", {})
        self.w = WD if self.mode == "full" else b.get("w", 820)
        src = jp(plan, L["file"])
        o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip().split(",")
        sw, sh = int(o[0]), int(o[1])
        if self.mode == "full":
            self.size = (WD, HT)
            vf = f"scale={WD}:{HT}:force_original_aspect_ratio=increase,crop={WD}:{HT}"
        else:
            self.size = (self.w, int(round(self.w * sh / sw / 2) * 2))
            vf = f"scale={self.size[0]}:{self.size[1]}"
        sp = L.get("speed", 1.0)
        vf = f"setpts=PTS/{sp}," + vf + f",fps={FPS}"
        self.cmd = ["ffmpeg", "-v", "error", "-ss", str(L.get("start", 0.0)), "-i", src, "-vf", vf,
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.proc, self.last = None, None
        self.cx, self.cy = b.get("cx", WD // 2), b.get("cy", 1290)
        self.radius, self.shadow = b.get("radius", 36), b.get("shadow", True)

    def frame(self):
        if self.proc is None:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        n = self.size[0] * self.size[1] * 3
        raw = self.proc.stdout.read(n)
        if len(raw) == n:
            self.last = Image.frombytes("RGB", self.size, raw).convert("RGBA")
            if self.mode == "box":
                im = rounded(self.last, self.radius)
                if self.shadow:
                    bg, pad = gfxlib.card(self.size[0], self.size[1], r=self.radius)
                    bg.alpha_composite(im, (pad, pad)); im = bg
                self.last = im
        return self.last

    def __call__(self, fr, t):
        if not (self.t0 <= t < self.t1):
            if t >= self.t1 and self.proc is not None:  # done with this clip: free the decoder
                self.proc.kill(); self.proc.wait(); self.proc = None
            return
        im = self.frame()
        if im is None:
            return
        kind = self.L.get("in", "fade")
        fi, fo = self.L.get("in_dur", 0.2), self.L.get("out_dur", 0.15)
        al = ease_out(prog(t, self.t0, fi)) * (1 - ease_in(prog(t, self.t1 - fo, fo)))
        if kind == "cut":
            al = 1.0
        if self.mode == "full":
            dy = int((1 - ease_out(prog(t, self.t0, fi))) * HT * 0.25) if kind == "slide" else 0
            place(fr, im, 0, dy, alpha=al)
        else:
            sc = (0.9 + 0.1 * ease_out(prog(t, self.t0, fi))) if kind == "pop" else 1.0
            place(fr, im, self.cx, self.cy, scale=sc, alpha=al, anchor="c")


class ImageLayer:
    def __init__(self, L):
        self.L = L
        im = Image.open(jp(plan, L["file"])).convert("RGBA")
        w = L.get("w", im.width)
        self.im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
        self.t0 = layer_start(L, ws)
        self.t1 = L["t1"] if "t1" in L else self.t0 + L["dur"]

    def __call__(self, fr, t):
        al, sc = pop_alpha(t, self.t0, self.t1)
        if self.L.get("anim") == "fade":
            sc = 1.0
        y = self.L.get("cy", 1290) + gfxlib.bob(t, self.L.get("float", 0), 2.2)
        place(fr, self.im, self.L.get("cx", WD // 2), y, scale=sc, alpha=al, anchor="c")


class SplitLayer:
    """Top-half panel + speaker re-framed into the bottom half. Must come before other layers."""
    def __init__(self, L):
        self.L = L
        self.t0 = layer_start(L, ws)
        self.t1 = L["t1"] if "t1" in L else self.t0 + L["dur"]
        self.bg = hex_rgb(L.get("bg", "#1E1A18"))
        self.eye_y = L.get("eye_y", 1300)
        self.eye_src = plan.get("framing", {}).get("eye_target", 690)
        self.fill = None
        if L.get("clip"):
            self.fill = ClipLayer({"file": L["clip"], "t0": self.t0, "t1": self.t1, "mode": "full", "in": "cut",
                                   "start": L.get("clip_start", 0.0), "speed": L.get("speed", 1.0)})
            self.fill.size = (WD, HT)
        elif L.get("image"):
            im = Image.open(jp(plan, L["image"])).convert("RGBA")
            r = max(WD / im.width, 960 / im.height)
            im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
            l, tp = (im.width - WD) // 2, (im.height - 960) // 2
            self.img = im.crop((l, tp, l + WD, tp + 960))
        self.panel_bg = Image.new("RGBA", (WD, 960), (*self.bg, 255))

    def __call__(self, fr, t):
        if not (self.t0 <= t < self.t1):
            if t >= self.t1 and self.fill is not None and self.fill.proc is not None:
                self.fill.proc.kill(); self.fill.proc = None
            return
        fi, fo = self.L.get("in_dur", 0.2), self.L.get("out_dur", 0.15)
        k = ease_out(prog(t, self.t0, fi)) * (1 - ease_in(prog(t, self.t1 - fo, fo)))
        # speaker: take a 960-tall window around the eyes, slide it into the bottom half
        y0 = int(min(max(self.eye_src - (self.eye_y - 960), 0), HT - 960))
        spk = fr.crop((0, y0, WD, y0 + 960))
        panel = self.panel_bg.copy()
        if self.fill is not None:
            f = self.fill.frame()
            if f is not None:
                panel = f.crop((0, (HT - 960) // 2, WD, (HT - 960) // 2 + 960))
        elif getattr(self, "img", None) is not None:
            panel = self.img.copy()
        canvas = fr.copy()
        canvas.paste(spk, (0, 960))
        canvas.paste(panel, (0, 0))
        # seam: thin soft line
        canvas.alpha_composite(Image.new("RGBA", (WD, 3), (255, 255, 255, 70)), (0, 958))
        if k >= 0.999:
            fr.paste(canvas, (0, 0))
        else:  # speaker re-frame is a clean cut; the panel slides down from the top (and back up on exit)
            off = int((1 - k) * 960)
            mixed = canvas.copy()
            mixed.paste(self.panel_bg, (0, 0))  # clean cut to the split; panel content slides in over its own colour
            mixed.paste(canvas.crop((0, 0, WD, 960)), (0, -off))
            fr.paste(mixed, (0, 0))


class FlashLayer:
    def __init__(self, L):
        self.t = event_time(L, ws); self.col = hex_rgb(L.get("colour", "#FFFFFF"))
        self.peak = L.get("peak", 0.85); self.fr = L.get("frames", 3)

    def __call__(self, fr, t):
        x = (t - self.t) * FPS / (self.fr / 2)
        if -1.2 < x < 1.6:
            al = self.peak * (1 - abs(x) / (1.2 if x < 0 else 1.6))
            fr.alpha_composite(Image.new("RGBA", (WD, HT), (*self.col, int(255 * max(0, min(1, al))))))


layers = []
for L in plan.get("layers", []):
    k = L["type"]
    if k == "clip":
        layers.append(ClipLayer(L))
    elif k == "image":
        layers.append(ImageLayer(L))
    elif k == "flash":
        layers.append(FlashLayer(L))
    elif k == "split":
        layers.append(SplitLayer(L))
    elif k == "python":
        g = {n: getattr(gfxlib, n) for n in dir(gfxlib) if not n.startswith("_")}
        g.update(PLAN=plan, WORDS=WORDS, ws=ws, TIMELINE=TIMELINE, TOTAL=TOTAL, FPS=FPS, WD=WD, HT=HT, PAL=PAL)
        mod = runpy.run_path(jp(plan, L["file"]), init_globals=g)
        layers += mod["LAYERS"]


def render(base, t):
    fr = base.convert("RGBA")
    for L in layers:
        L(fr, t)
    return fr.convert("RGB")


if "--stills" in sys.argv:
    os.makedirs(os.path.join(work, "stills"), exist_ok=True)
    for t in [float(x) for x in sys.argv[sys.argv.index("--stills") + 1].split(",")]:
        for L in layers:  # clips stream sequentially; reset for stills
            if isinstance(L, ClipLayer):
                L.cmd[L.cmd.index("-ss") + 1] = str(L.L.get("start", 0.0) + max(0.0, t - L.t0) * L.L.get("speed", 1.0))
                if L.proc is not None:
                    L.proc.kill(); L.proc.wait()
                L.proc = None; L.last = None
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{min(t, TOTAL - 0.1):.3f}", "-i", aroll, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        out = os.path.join(work, "stills", f"g_{t:05.2f}.png")
        render(Image.frombytes("RGB", (WD, HT), raw), t).save(out); print(out)
    # one contact sheet of this preview run (with the safe-zone overlay) to look at
    from PIL import ImageDraw
    ts = [float(x) for x in sys.argv[sys.argv.index("--stills") + 1].split(",")]
    ov = Image.open(os.path.join(os.environ.get("ADKIT_ASSETS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")),
                                 "overlays", "safezone_9x16_qa.png")).convert("RGBA").resize((360, 640))
    cols = min(6, len(ts)); rows = (len(ts) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 364, rows * 664), "white"); d = ImageDraw.Draw(sheet)
    for i, t in enumerate(ts):
        im = Image.open(os.path.join(work, "stills", f"g_{t:05.2f}.png")).convert("RGBA").resize((360, 640))
        im.alpha_composite(ov)
        x, y = (i % cols) * 364, (i // cols) * 664
        sheet.paste(im.convert("RGB"), (x, y + 20)); d.text((x + 4, y + 4), f"{t:.2f}s", fill="black")
    sp = os.path.join(work, "stills", "sheet.jpg"); sheet.save(sp, quality=85); print("sheet:", sp)
    sys.exit()

out = jp(plan, plan.get("out", "out/final.mp4"))
os.makedirs(os.path.dirname(out), exist_ok=True)
subs = os.path.join(work, "captions.ass").replace(":", r"\:").replace("'", r"\'")
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", aroll, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WD}x{HT}", "-r", str(FPS),
                        "-i", "-", "-i", os.path.join(work, "mix.wav"), "-vf", f"subtitles='{subs}'",
                        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out],
                       stdin=subprocess.PIPE)
n_total, last = int(round(TOTAL * FPS)), None
for n in range(n_total):
    raw = dec.stdout.read(WD * HT * 3)
    if len(raw) == WD * HT * 3:
        last = Image.frombytes("RGB", (WD, HT), raw)
    enc.stdin.write(render(last, n / FPS).tobytes())
    if n % 150 == 0:
        print(f"frame {n}/{n_total}", flush=True)
enc.stdin.close(); enc.wait(); dec.kill()
for L in layers:
    if isinstance(L, ClipLayer) and L.proc is not None:
        L.proc.kill()
print("->", out)
