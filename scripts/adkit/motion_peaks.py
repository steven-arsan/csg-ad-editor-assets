#!/usr/bin/env python3
"""Find the motion moments in a clip (e.g. a Higgsfield animation) so SFX can hit them.

    python3 motion_peaks.py CLIP [--at 15.3] [--top 6]

Prints the strongest motion peaks (arrivals, impacts, fast moves) as clip time, and as ad time if --at
gives the time the clip starts in the ad. Use these as SFX "t" values (whoosh into the move, hit on the peak).
"""
import argparse
import subprocess

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("clip")
ap.add_argument("--at", type=float, default=None, help="ad time where the clip starts")
ap.add_argument("--top", type=int, default=6)
ap.add_argument("--fps", type=int, default=30)
a = ap.parse_args()

w, h = 96, 170
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.clip, "-vf", f"fps={a.fps},scale={w}:{h},format=gray",
                      "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
diff = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
k = 3
sm = np.convolve(diff, np.ones(k) / k, mode="same")
peaks = [i for i in range(1, len(sm) - 1) if sm[i] >= sm[i - 1] and sm[i] > sm[i + 1] and sm[i] > sm.mean() + 0.5 * sm.std()]
peaks = sorted(peaks, key=lambda i: -sm[i])[:a.top]
print(f"{a.clip}: {len(fr) / a.fps:.2f}s, mean motion {sm.mean():.2f}")
for i in sorted(peaks):
    t = (i + 1) / a.fps
    rel = sm[i] / (sm.max() or 1)
    kind = "big" if rel > 0.75 else "medium" if rel > 0.45 else "small"
    print(f"  peak {t:5.2f}s" + (f"  (ad {a.at + t:6.2f}s)" if a.at is not None else "") + f"  strength {rel:.2f} [{kind}]")
