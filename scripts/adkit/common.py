"""Shared helpers for the adkit pipeline (ad-video-editor skill).

Layout assumed (paths in the plan are relative to the job folder):
    job/
      plan.json          the edit plan (see README.md)
      raw/ refs/ work/ out/
      assets -> the cloned csg-ad-editor-assets repo (or set ADKIT_ASSETS)
"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.environ.get("ADKIT_ASSETS", os.path.normpath(os.path.join(HERE, "..", "..")))
WD, HT = 1080, 1920


def load_plan(path):
    plan = json.load(open(path))
    plan.setdefault("fps", 30)
    plan["_dir"] = os.path.dirname(os.path.abspath(path))
    return plan


def jp(plan, rel):
    """Resolve a plan path: absolute, relative to the job folder, or 'assets:...' inside the asset repo."""
    if rel.startswith("assets:"):
        return os.path.join(ASSETS, rel[len("assets:"):])
    return rel if os.path.isabs(rel) else os.path.join(plan["_dir"], rel)


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def ffprobe_duration(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip()
    return float(o)


def loudness(path, extra_af=""):
    """Integrated LUFS and true peak of a file (optionally after a filter)."""
    af = (extra_af + "," if extra_af else "") + "ebur128=peak=true"
    o = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", af, "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", o)
    P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", o)
    return (float(I[-1]) if I else None, float(P[-1]) if P else None)


def model_path(work):
    """Rebuild the Whisper model from its parts in the asset repo (once per job)."""
    out = os.path.join(work, "ggml-small.bin")
    if not os.path.exists(out) or os.path.getsize(out) != 487601967:
        parts = sorted(f for f in os.listdir(os.path.join(ASSETS, "models")) if f.startswith("ggml-small.bin.part-"))
        with open(out, "wb") as w:
            for p in parts:
                with open(os.path.join(ASSETS, "models", p), "rb") as r:
                    w.write(r.read())
    return out


def ass_time(t):
    t = max(0.0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ass_colour(h):
    """#RRGGBB -> ASS &HBBGGRR&"""
    r, g, b = hex_rgb(h)
    return f"&H{b:02X}{g:02X}{r:02X}&"


def words_starts(words):
    return [w["s"] for w in words]


def layer_start(L, ws):
    """Layer start: "t0" seconds, or "at_w" = word index (+ "dt"). ("w" on layers means width.)"""
    if "t0" in L:
        return float(L["t0"])
    return ws[int(L["at_w"])] + float(L.get("dt", 0.0))


def event_time(ev, ws):
    """An event time given as {"t": seconds} or {"w": word_index, "dt": offset}."""
    if "t" in ev:
        return float(ev["t"])
    return ws[int(ev["w"])] + float(ev.get("dt", 0.0))
