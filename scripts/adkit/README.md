# adkit: the ad-video-editor pipeline

Tested scripts that do the mechanical work of an edit. Claude's job is the **decisions**, written into one
`plan.json`; the scripts turn the plan into the video. Don't rewrite this machinery per job. If a script is missing
something, extend the script (and push the fix to this repo) rather than writing a one-off copy.

## Job layout

```
job/
  plan.json            # the edit plan (schema below)
  assets -> clone of csg-ad-editor-assets   (ln -s, or set ADKIT_ASSETS=/path/to/assets)
  raw/  refs/  work/  out/
```
Paths inside the plan are relative to `job/`; `assets:...` means a path inside the asset repo.
Install fonts first: `mkdir -p ~/.fonts && cp assets/fonts/*.ttf assets/fonts/*.otf ~/.fonts/ && fc-cache -f`
Python deps: `pip install --break-system-packages pywhispercpp numpy pillow`

## Order of work (K = assets/scripts/adkit)

| Step | Command | Output |
|---|---|---|
| 1. Transcribe raw takes | `python3 $K/transcribe.py raw/* --regions` | `work/<take>.words.json`, `.regions.json` and printed speech regions with times: pick takes from these |
| 2. Find face positions | `python3 $K/framing.py plan.json` | `work/framing.jpg` with a 10% grid: write `framing.face` in the plan |
| 3. Cut + frame A-roll | `python3 $K/cut.py plan.json` | `work/aroll.mov` (1080x1920), `work/timeline.json` |
| 4. Word timings of the cut | `python3 $K/transcribe.py work/aroll.mov` | `work/aroll.words.json`; captions, SFX and layers reference these word indices (`w`) |
| 5. Captions | `python3 $K/captions.py plan.json --draft` then edit chunks into the plan, then `python3 $K/captions.py plan.json` | `work/captions.ass` |
| 6. Generated clips (Higgsfield) | follow `assets/docs/higgsfield-guide.md`; download into `work/gen/`, then `python3 $K/motion_peaks.py work/gen/x.mp4 --at T` | motion peaks for SFX timing |
| 7. Mix | `python3 $K/mix.py plan.json` | `work/mix.wav` (-14 LUFS), stems, measured music gap |
| 8. Validate | `python3 $K/validate.py plan.json` | errors (fix all) and warnings (fix or accept consciously) |
| 9. Preview frames | `python3 $K/compose.py plan.json --stills 3,8.5,16` (one moment inside every beat + mid-transition) | `work/stills/sheet.jpg` with safe zones (no captions) |
| 10. Render | `python3 $K/compose.py plan.json` | `plan.out` MP4 (graphics + burned captions + mix) |
| 11. QA | `python3 $K/qa.py plan.json` | `work/qa/pass_N/` sheets, safe-zone frames, `report.md` |

Revisions = copy `plan.json` to `plan_vN.json`, edit, then re-run from the step that changed (e.g. new music: 7 + 8 + 10 + 11). Render each round to a new file (`..._v2.mp4`); never overwrite a version the user has seen.
A 30 s ad renders in about 30 s; QA takes about 40 s.

## plan.json

```jsonc
{
  "name": "Ad 1 | Client | Batch 1",
  "fps": 30, "language": "en",
  "out": "out/Ad 1 - Client - Batch 1.mp4",
  "sources": {"S1": "raw/Scene_1.mov", "S2": "raw/Scene_2.MOV"},
  "framing": {"eye_target": 690, "face": {"S1": [0.49, 0.46], "S2": [0.53, 0.50]}},   // [cx, eye_y] fractions of the source
  "grade": "eq=contrast=1.04:saturation=1.03",                                         // light correction only
  "palette": {"bg": "#FAF6F1", "accent": "#B98A7C", "ink": "#3B2F2B"},                // available to layers as PAL
  "cut": [ {"src": "S1", "in": 30.67, "out": 31.55, "scale": 118, "text": "Medspa owners,"} ],
       // raw-source seconds incl. 2-4 frames of handle; scale 100 = full-height crop; alternate base/punch (118/130)
       // text = what was SAID in that segment (QA compares the render against it)
  "captions": {"chunks": [{"w": 0, "text": "Med spa owners,"}, {"w": 3, "text": "[s]summer[/s] is here."}],
               "hide": [[15.0, 18.4]], "end": 28.9,
               "style": {"font": "Inter ExtraBold", "size": 70, "colour": "#FAF6F1", "accent_font": "DM Serif Display",
                         "accent_size": 84, "accent_colour": "#B98A7C", "y": 996}},
  "audio": {"music": {"file": "assets:music/paid/<track>", "start": 0, "gap_db": 16, "duck_db": 5},
            "sfx": [{"sound": "kit:impacts/impact-medium-soft", "t": 0.03, "peak": -17},
                    {"sound": "csg:pop_text-icon-in_Pop 01.wav", "w": 11, "dt": -0.03, "peak": -18}]},
  "layers": [
    {"type": "clip", "file": "work/gen/calendar.mp4", "at_w": 51, "dt": -0.1, "t1": 18.4, "mode": "full", "in": "slide"},
    {"type": "clip", "file": "work/gen/phone.mp4", "t0": 9.5, "t1": 12.8, "mode": "box", "box": {"cx": 540, "cy": 1290, "w": 760}},
    {"type": "image", "file": "work/gen/house.png", "t0": 3.0, "t1": 5.8, "cx": 540, "cy": 1290, "w": 640, "float": 6},
    {"type": "split", "t0": 7.7, "t1": 15.2, "bg": "#2A2320", "eye_y": 1290},   // split screen: panel top, speaker bottom (list splits first)
    {"type": "flash", "t": 7.7, "colour": "#FFFFFF"},
    {"type": "python", "file": "work/layers.py"}
  ]
}
```

Times can be seconds or word indices into `work/aroll.words.json`: SFX and flashes use `"t"` or `"w"` (+ `"dt"`); clip/image layers use `"t0"` or `"at_w"` (+ `"dt"`), because `"w"` on a layer means its width. Layers end at `"t1"` or after `"dur"`.

### Python layers (code graphics)
For counters, labels and UI on top of generated scenes, kinetic headlines, end cards: write `work/layers.py` that
defines `LAYERS = [fn(frame, t), ...]`. It gets `PLAN, WORDS, ws, TIMELINE, TOTAL, FPS, WD, HT, PAL` and all of
`gfxlib` (card, place, pop_alpha, headline, counter_text, gradient_bg, emoji, font, easing...) without importing.
`examples/ad1_csg/layers.py` is a complete worked example (revenue counter, 3-step tracker, call checklist,
calendar fill, notification, CTA button, end card, flashes).

## Files
- `common.py`: paths, plan loading, loudness, model rebuild
- `transcribe.py`, `framing.py`, `cut.py`, `captions.py`, `mix.py`, `validate.py`, `compose.py`, `qa.py`, `motion_peaks.py`
- `gfxlib.py`: drawing helpers
- `examples/ad1_csg/`: plan + layers from the first real ad (Clear Sight Growth, Batch 1)
