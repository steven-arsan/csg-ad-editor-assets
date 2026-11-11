#!/usr/bin/env python3
"""Audio mix: cleaned dialogue + music bed (ducked from the word timings) + SFX, mastered to -14 LUFS.

    python3 mix.py plan.json

plan["audio"] = {
  "music": {"file": "assets:music/paid/mid_sleek-electronic_Else - Paris.m4a", "start": 0.0,
            "gap_db": 14,      # music loudness below dialogue, measured after ducking (12-16 = clearly audible, under the voice)
            "duck_db": 5,      # extra dip while someone is speaking (4-6)
            "fade_out": 1.0},
  "sfx": [ {"sound": "kit:impacts/impact-medium-soft", "t": 0.03, "peak": -17},
           {"sound": "csg:pop_text-icon-in_Pop 01.wav", "w": 11, "dt": -0.03, "peak": -18},
           {"sound": "kit:data/data-countup-short", "w": 12, "peak": -20, "dur": 1.2} ]
}
  sound : "kit:<category>/<id>" (sync point read from sfx/kit/sounds.json),
          "csg:<file name in sfx/>" (sync point from sfx/csg_sync.json), or a job path (set "sync" yourself)
  t / w+dt : WHEN THE SOUND SHOULD HIT (its sync point lands here). w = word index in the A-roll transcript.
  peak  : target peak in dBFS before mastering (-16 = present, -20 = light)
  trim  : [a, b] use only that part of the file (e.g. one stroke of the highlighter); sync is relative to a
  dur   : cut the sound after this many seconds (with a short fade)
Each sound file may be used at most twice (enforced).

Needs work/aroll.mov and work/aroll.words.json. Writes work/mix.wav, work/stems/{dialogue,music,sfx}.wav
and prints the measured dialogue/music gap.
"""
import collections
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ASSETS, event_time, ffprobe_duration, jp, load_plan, loudness  # noqa: E402

SR = 48000
plan = load_plan(sys.argv[1])
work = os.path.join(plan["_dir"], "work")
stems = os.path.join(work, "stems"); os.makedirs(stems, exist_ok=True)
A = plan.get("audio", {})
W = json.load(open(os.path.join(work, "aroll.words.json")))
ws = [w["s"] for w in W]
aroll = os.path.join(work, "aroll.mov")
TOTAL = plan.get("duration") or ffprobe_duration(aroll)
N = int(TOTAL * SR)

KIT = {s["id"]: s for s in json.load(open(os.path.join(ASSETS, "sfx", "kit", "sounds.json")))["sounds"]}
CSG = json.load(open(os.path.join(ASSETS, "sfx", "csg_sync.json")))


def decode(path, extra=""):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-af", (extra + "," if extra else "") + f"aresample={SR}",
                          "-ac", "2", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def write(path, x):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                          "-c:a", "pcm_s24le", path], stdin=subprocess.PIPE)
    p.stdin.write(np.ascontiguousarray(x, dtype=np.float32).tobytes()); p.stdin.close(); p.wait()


def fit(x):
    out = np.zeros((N, 2), np.float32); n = min(N, len(x)); out[:n] = x[:n]; return out


# 1) dialogue: clean, level to -16 LUFS, mono mic onto both channels
dlg = fit(decode(aroll, "pan=mono|c0=c0,highpass=f=80,afftdn=nf=-50,"
                        "acompressor=threshold=-24dB:ratio=2.5:attack=8:release=120:makeup=2,"
                        "loudnorm=I=-16:TP=-2:LRA=8,pan=stereo|c0=c0|c1=c0"))
write(os.path.join(stems, "dialogue.wav"), dlg)
dlg_lufs = loudness(os.path.join(stems, "dialogue.wav"))[0]

# 2) music: set the bed gap_db under the dialogue, then duck while speaking (envelope from word timings)
mus = np.zeros((N, 2), np.float32)
M = A.get("music")
if M:
    m = decode(jp(plan, M["file"]))
    st = int(M.get("start", 0.0) * SR)
    m = m[st:st + N]
    if len(m) < N:  # loop if the track is shorter than the ad
        m = np.concatenate([m] * (N // max(1, len(m)) + 1))[:N]
    m = fit(m)
    tmp = os.path.join(stems, "_m.wav"); write(tmp, m)
    m_lufs = loudness(tmp)[0]
    gain = 10 ** ((dlg_lufs - M.get("gap_db", 14) - m_lufs) / 20)
    speech = np.zeros(N, np.float32)
    for w in W:  # merge words into speech spans, bridging gaps under 0.35 s
        a, b = int(max(0, w["s"] - 0.05) * SR), int(min(TOTAL, w["e"] + 0.05) * SR)
        speech[a:b] = 1.0
    gaps = np.flatnonzero(np.diff(np.r_[1, speech, 1]))
    for a, b in zip(gaps[::2], gaps[1::2]):
        if (b - a) < 0.35 * SR and a > 0:
            speech[a:b] = 1.0
    k = int(0.12 * SR)  # 120 ms ramps
    env = np.convolve(speech, np.ones(k) / k, mode="same")
    duck = 10 ** (-M.get("duck_db", 5) * env / 20)
    fo = int(M.get("fade_out", 1.0) * SR); fi = int(M.get("fade_in", 0.3) * SR)
    fade = np.ones(N, np.float32)
    if fi: fade[:fi] = np.linspace(0, 1, fi)
    if fo: fade[-fo:] = np.linspace(1, 0, fo)
    mus = m * (gain * duck * fade)[:, None]
    write(tmp, mus)  # correct so the gap INCLUDING ducking is exactly gap_db
    mus *= 10 ** ((dlg_lufs - M.get("gap_db", 14) - loudness(tmp)[0]) / 20)
    os.remove(tmp)
write(os.path.join(stems, "music.wav"), mus)

# 3) SFX at their sync points
sfx = np.zeros((N, 2), np.float32)
uses = collections.Counter()
for ev in A.get("sfx", []):
    snd = ev["sound"]
    if snd.startswith("kit:"):
        meta = KIT[snd.split("/")[-1]]
        path, sync = os.path.join(ASSETS, "sfx", "kit", meta["file"]), meta["sync"]["at"]
    elif snd.startswith("csg:"):
        name = snd[4:]
        path, sync = os.path.join(ASSETS, "sfx", name), CSG.get(name, {}).get("sync", 0.0)
    else:
        path, sync = jp(plan, snd), 0.0
    sync = ev.get("sync", sync)
    uses[path] += 1
    x = decode(path)
    if "trim" in ev:
        a, b = ev["trim"]; x = x[int(a * SR):int(b * SR)]
        if "sync" not in ev:
            sync = max(0.0, sync - a)
    if "dur" in ev:
        x = x[:int(ev["dur"] * SR)]
        f = min(len(x), int(0.03 * SR)); x[-f:] *= np.linspace(1, 0, f)[:, None]
    pk = np.abs(x).max() or 1.0
    x = x * (10 ** (ev.get("peak", -18) / 20) / pk)
    t_hit = event_time(ev, ws)
    s = int((t_hit - sync) * SR)
    if s < 0:
        x, s = x[-s:], 0
    n = min(len(x), N - s)
    if n > 0:
        sfx[s:s + n] += x[:n]
over = {os.path.basename(p): c for p, c in uses.items() if c > 2}
if over:
    sys.exit(f"SFX used more than twice: {over}")
write(os.path.join(stems, "sfx.wav"), sfx)

# 4) sum + two-pass loudnorm to -14 LUFS / -1.5 dBTP
pre = os.path.join(work, "mix_pre.wav")
write(pre, dlg + mus + sfx)
o = subprocess.run(["ffmpeg", "-nostats", "-i", pre, "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
m = json.loads(o[o.rindex("{"):])
af = (f"loudnorm=I=-14:TP=-1.5:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
      f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample={SR}")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", pre, "-af", af, "-c:a", "pcm_s24le", os.path.join(work, "mix.wav")], check=True)
ml = loudness(os.path.join(stems, "music.wav"))[0] if M else None
print(f"dialogue {dlg_lufs:.1f} LUFS | music bed {ml if ml is None else round(ml, 1)} LUFS "
      f"(gap {None if ml is None else round(dlg_lufs - ml, 1)} dB incl. ducking) | SFX uses: "
      f"{ {os.path.basename(p): c for p, c in uses.items()} }")
print("final:", loudness(os.path.join(work, "mix.wav")))
