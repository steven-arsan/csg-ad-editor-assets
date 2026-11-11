# Higgsfield guide: story animations for ads

How the ad-video-editor skill plans, generates, checks and places Higgsfield visuals.
Code (adkit) does everything else; this file is only about generated imagery.

**Core rule: the speaker is the ad.** She stays on screen for at least ~75% of the runtime. Visuals sit over or
beside her (UI cards, mockups, framed inserts, cut-out objects). Max 2 full-screen cutaways per ad, each <= 2s.
**No AI-generated people** (staff, clients, crowds, hands, faces) unless the prompt explicitly asks: they look
staged next to a real speaker. Higgsfield is an accent for objects and settings, not the backbone of the ad.

## 1. Plan beats first: one visual per beat, varied layouts

Split the cut (after `transcribe.py work/aroll.mov`) into beats of one thought each, usually 1.5-4s.
Give every beat ONE primary treatment from this menu, and **never use the same treatment twice in a row**
if the next beat can be different:

| The line is about... | Treatment | adkit layer |
|---|---|---|
| the speaker's opinion, a question, emotion, the CTA | speaker on screen + kinetic word or caption accent | captions / `python` layer |
| a concrete thing, place, result or moment | framed insert or cut-out object over the speaker; a **full-screen cutaway** (<= 2s, max 2 per ad) only for the single biggest moment | `clip` mode `box` / `image`; rarely `clip` mode `full` |
| something the viewer should see while the speaker keeps talking | **framed clip** (box) over the speaker, or top half with speaker below | `clip` mode `box` |
| a number, a rule, a mechanism, steps | UI/data insert (counter, steps, checklist, calendar) built in code; for a run of steps use a **split screen** (panel on top, speaker below) with big numbered steps | `python` layer, `split` layer |
| an object that should "pop" out | cut-out element (transparent PNG) with a float | `image` |
| a contrast or before/after | two clips in sequence, or box over full | two `clip` layers |

Write the beat table into `work/notes.md`: time, words, treatment, visual idea (one line), look
(story-world or cinematic), SFX idea. If a checkpoint was requested, show it before generating.
**If nothing fits a beat, stay on the speaker with a strong caption accent.** A generic visual is worse than none.

## 2. What to generate (objects and settings, no people)

Good uses: a premium phone or tablet to put a code-drawn UI screen on, a calendar or desk object, a product
close-up, a soft on-palette background texture behind a card, one short establishing shot of an EMPTY premium
space. Pick one look per ad (soft-3D or photoreal) and keep it consistent (palette, light, grain).
Workflow: style key image, then matching images (style key as reference), then cut out (`remove_background`) or
frame them and **animate in code** (push-in, parallax, float, pop). Generate video only for 1-2 moments where real
motion matters.

## 3. Models and settings (check `models_explore` if anything changed)

- **Images**: `generate_image` with the default model (`gpt_image_2_6`), aspect `9:16`, or `1:1` for box/cut-outs.
  Generate the **style key** first; pass its job_id as an image reference (`medias` role per the model) to every later image.
- **Pick the cheapest model that looks right**: preview with `get_cost` and compare (`models_explore`).
  Observed costs: images (GPT Image 2.6) 0.25-1.5 credits; short video on Kling 4.0 Flash 9-12; Seedance 2.5 5s:
  480p draft 15, 720p 35, 1080p 80. **Default budget: 25 credits per ad** unless the prompt sets one. Check `balance`
  first; if it can't cover the plan or runs out, stop and build those beats in code (tell the user).
- **Video** (only when the prompt allows premium, or a cheaper model can't do it): `generate_video`, model `seedance_2_5`:
  - image-to-video: `mode: "omni_reference"`, `medias: [{"role": "start_image", "value": <image job_id>}]`
    (optionally `end_image` to land on a composed final frame)
  - text-to-video: `mode: "t2v"`
  - always: `aspect_ratio: "9:16"` (or `"1:1"` for boxes), `duration: 4-6`, `generate_audio: false`
- **Seedance only: draft first, then finalize** when a retry is likely (new style, complex motion): generate with `draft: true` (480p, cheaper). Check the motion, then
  finalize the keepers with `draft_job_id: <draft job>` and `resolution: "1080p"`, `bitrate_mode: "high"`.
  Never finalize a shot you haven't looked at.
- **Cost**: `get_cost: true` on one representative request, multiplied by the count, goes in the plan before anything runs.
- **Parallel**: independent shots go in ONE `generate_video_batch` / `generate_image_batch` call (up to 12),
  then `jobs_wait` (max 15s per call; repeat until terminal). Don't submit one by one.
- On a timeout don't resubmit blindly: keep the job IDs and check them first.
- Download results to `job/work/gen/` with readable names (`03_leads_arrive.mp4`). Keep every prompt in
  `work/gen/prompts/<shot>_v1.txt` and never overwrite; write `_v2` and so on.

## 4. Prompt template (images and video)

Concrete, checkable statements beat adjectives. Explicit failure conditions stop the common drifts
(text in frame, plastic AI look, extra cuts, lookalike faces).

```
<SHOT NAME> - <IMAGE | IMAGE-TO-VIDEO | TEXT-TO-VIDEO>

FORMAT
9:16 vertical, ONE continuous shot, no cuts. <Story-world: soft-3D illustrated, matte materials, gentle
global illumination | Cinematic: photoreal 35 mm film frame, not CGI>. NO TEXT OF ANY KIND: no letters,
numbers, logos, UI labels, signs or watermarks.

THE ONE IDEA
One sentence: what the viewer must understand in half a second (it acts out the spoken line).

FRAMING
Where the subject sits (keep the main action in the middle 70% of the frame, clear of the top 15% and the
bottom 15%), camera height, lens feel, empty space left for code-drawn text/numbers (say where).
IF <checkable failure>, THE SHOT IS WRONG. HARD FAILURE CONDITION.

ACTION, SECOND BY SECOND (video)
0-1 s: ... / 1-2 s: ... / 2-4 s: ... (the key arrival/reveal at a named second, to sync SFX)
Camera: what it does (slow push-in 5%, gentle orbit) and what it never does (no cut, no whip, no zoom snap).

PEOPLE
None. ZERO people, hands or faces in frame (unless the prompt explicitly asked for people).

PALETTE AND LIGHT
Exact palette from the plan (e.g. warm white, nude, soft blush, one muted rose-gold accent), light
direction and quality, mood.

STYLE MATCH (after the style key)
"Match the reference image exactly in materials, lighting, palette, camera height and level of detail."

BANS
People / hands / faces / text / logos / real brands / extra cuts / clutter / neon or saturated colours / AI-smooth plastic look.
```

## 5. Check every result before using it

Look at frames from each clip (`motion_peaks.py` prints its length; grab 3-4 stills with ffmpeg):
- garbled or readable text, logos, numbers: regenerate (or re-run as `video_edit`: "remove all lettering, change nothing else")
- a face that resembles a real person: regenerate with a more specific, different description
- off-palette, off-style versus the style key, or cluttered: regenerate with the failure written into the prompt
- motion too slow or too busy: adjust the second-by-second action
One retry per shot; if it still fails, build that beat in code and note it in the report.

## 6. Place and time it

- Measure each clip (`ffprobe`): generated lengths drift. Set the layer `t0`/`t1` on the words it illustrates
  (max ~5s; full-screen cutaways without the speaker max ~3s unless the line needs longer). Use `start`/`speed`
  to land the clip's key moment on the stressed word.
- `python3 assets/scripts/adkit/motion_peaks.py work/gen/x.mp4 --at <t0>` prints the motion peaks in ad time.
  Put the SFX there: whoosh into the move (`sync` = middle of the move), hit/shimmer on the arrival, a riser into
  the biggest reveal.
- Code-drawn text, numbers and UI go on top of the clip in `work/layers.py`, timed to the words.

## 7. Rights and safety

Only generated, client-owned or properly licensed material. No real people, celebrity lookalikes, real company
logos, famous characters or film scenes. **Never generate proof** (results, screenshots, testimonials, news):
proof comes only from real client assets.
