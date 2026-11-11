#!/usr/bin/env python3
"""Word-level transcription with the bundled Whisper model.

    python3 transcribe.py MEDIA [MEDIA ...] [--lang en|fr] [--out-dir work] [--regions]

For each file writes <out-dir>/<name>.words.json  = [{"w": word, "s": start, "e": end}, ...]
and prints readable lines with timestamps.

--regions also detects silences and re-transcribes each speech region on its own, which is
more reliable for picking takes in long raw clips full of restarts. Writes <name>.regions.json
= [{"s","e","text"}].
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import model_path  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("media", nargs="+")
ap.add_argument("--lang", default="en")
ap.add_argument("--out-dir", default="work")
ap.add_argument("--regions", action="store_true")
ap.add_argument("--noise", default="-35dB")
ap.add_argument("--min-sil", type=float, default=0.25)
a = ap.parse_args()
os.makedirs(a.out_dir, exist_ok=True)

from pywhispercpp.model import Model  # noqa: E402

MP = model_path(a.out_dir)
word_model = Model(MP, token_timestamps=True, max_len=1, split_on_word=True, language=a.lang,
                   n_threads=os.cpu_count(), print_progress=False, print_realtime=False)
plain_model = None


def wav16(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", dst], check=True)


for src in a.media:
    name = os.path.splitext(os.path.basename(src))[0]
    wav = os.path.join(a.out_dir, name + ".16k.wav")
    wav16(src, wav)
    words = [{"w": s.text.strip(), "s": round(s.t0 / 100, 3), "e": round(s.t1 / 100, 3)}
             for s in word_model.transcribe(wav) if s.text.strip()]
    json.dump(words, open(os.path.join(a.out_dir, name + ".words.json"), "w"), indent=0)
    print(f"== {name}: {len(words)} words")
    line, t0 = [], None
    for i, w in enumerate(words):
        if t0 is None:
            t0, i0 = w["s"], i
        line.append(w["w"])
        if len(line) >= 10 or w["w"].endswith((".", "?", "!")):
            print(f"[{t0:7.2f}-{w['e']:7.2f}] (w{i0}) " + " ".join(line))
            line, t0 = [], None
    if line:
        print(f"[{t0:7.2f}] (w{i0}) " + " ".join(line))

    if a.regions:
        o = subprocess.run(["ffmpeg", "-nostats", "-i", wav, "-af", f"silencedetect=n={a.noise}:d={a.min_sil}", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        sil, cur = [], None
        for ln in o.splitlines():
            if "silence_start" in ln:
                cur = float(ln.split("silence_start:")[1])
            elif "silence_end" in ln and cur is not None:
                sil.append((cur, float(ln.split("silence_end:")[1].split("|")[0]))); cur = None
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav],
                                   capture_output=True, text=True).stdout)
        regs, pos = [], 0.0
        for s, e in sil:
            if s > pos + 0.1:
                regs.append((pos, s))
            pos = e
        if dur > pos + 0.1:
            regs.append((pos, dur))
        if plain_model is None:
            plain_model = Model(MP, language=a.lang, n_threads=os.cpu_count(), print_progress=False, print_realtime=False)
        out = []
        print(f"-- {name}: speech regions")
        for s, e in regs:
            tmp = os.path.join(a.out_dir, "_region.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, s - 0.05):.3f}", "-to", f"{e + 0.05:.3f}", "-i", wav,
                            "-af", "apad=pad_dur=0.6", tmp], check=True)
            txt = " ".join(x.text.strip() for x in plain_model.transcribe(tmp)).strip()
            out.append({"s": round(s, 3), "e": round(e, 3), "text": txt})
            print(f"  {s:7.2f}-{e:7.2f} ({e - s:4.2f}s) {txt}")
        json.dump(out, open(os.path.join(a.out_dir, name + ".regions.json"), "w"), indent=1)
