# SFX index

File naming: `category_description_original-title`. Categories: `transition`, `hit`, `pop`, `reveal`, `ui`, `ticker`, `positive`, `negative`, `money`, `text`.

Rules (from the skill):
- SFX only on transitions, overlay or screenshot pop-ins, and other on-screen events.
- Subtle, clearly under the voice (peaks ~10-14 dB below dialogue peaks).
- The same file at most twice per ad.

**Sync point** is where the sound's hit lands, measured from the start of the file. To make the hit land on an on-screen event at time T, start the file at `T - sync point` (use `adelay`). Trim any leading silence listed in the notes.

**Level** is the file's own loudness (integrated LUFS). Files marked quiet need +10-20 dB before mixing; normalise every SFX before setting it under the voice.

| File | Length | Sync point | Level | Use for | Notes |
|---|---|---|---|---|---|
| transition_whoosh-airy_Whoosh 7.wav | 2.9s | 0.71s | -20 LUFS | Swipes, slides, section changes, overlay sliding in/out | Soft, low-toned. Audible 0.21-1.70s |
| transition_riser-short_riser 2.mp3 | 1.7s | 1.69s (end) | -19.5 | Build-up into a reveal, hook transition, before a big claim | Rises to the end: align the END with the cut. Peaks hot (-0.5 dBTP), so lower it |
| transition_glitch-pixelate_Pixelate.wav | 1.0s | 0.01s | -41 (quiet) | Glitch/pixel transitions, digital or tech moments, pattern interrupts | Very quiet file: boost ~+20 dB |
| hit_deep-gong-boom_AMZA - Hit - Deep Gong.mp3 | 4.7s | 0.23s | -17.6 | First beat of the hook, bold claims, big number reveal | Deep and long tail (to ~4s). Fade the tail if it masks speech. Use sparingly |
| pop_text-icon-in_Pop 01.wav | 0.5s | 0.09s | -20 | Text, icons, stat cards and kinetic words popping in | Short and clean, the default "element appears" sound |
| reveal_camera-shutter_camera shutter 1.wav | 0.35s | 0.19s | quiet | Screenshots, proof cards, photo/testimonial pop-ins | Very short. Boost if it disappears under the voice |
| ui_mouse-click_Mouse Click.mp3 | 1.3s | 0.62s | -22.6 | Cursor clicks, buttons, selecting something on a screen recording | 0.59s of silence first: trim it. Clips (+0.4 dBTP), so lower it |
| ui_imessage-sent-received_iMessage (sent + received).mp3 | 10.8s | sent 0.60s, received 7.16s | -13.7 | Chat/DM/text-message screenshots | Two sounds in one file: cut out the one you need (0.60-0.94s sent, 7.16-7.50s received) |
| ticker_reel-ratchet_ES_Fishing Reel 14 - SFX Producer.mp3 | 9.6s | continuous | -28.7 | Number counters ticking up, progress bars, spinning/loading | Continuous ratcheting; trim to the counter's length and fade out. Bright, so keep it low |
| positive_chime-ding_Chime 1.mp3 | 1.6s | 0.08s | -25 | Checkmarks, "done", positive results, good outcome | |
| money_cash-register_Cash or money sound.mp3 | 3.0s | 1.01s | -22.6 | Revenue/sales results, $ numbers, ROI proof | Audible 0.48-1.42s |
| negative_wrong-buzz_Wrong.wav | 1.1s | 0.03s | -17.6 | Mistakes, "don't do this", red X, myths being busted | Harsh and bright; keep it short and low |
| text_marker-highlight_ES_Text Highlight Drag Marker Highlighter.mp3 | 26.5s | per stroke | -38 (quiet) | Highlighting a number or line on a screenshot, underline strokes | 13 separate strokes of increasing length. Short strokes: 0.87-1.22s, 1.99-2.31s, 2.97-3.30s. Medium: 3.99-4.91s, 5.65-6.64s. Long: 7.38-8.93s onward. Cut one stroke to match the highlight's draw time; boost ~+15 dB |

Missing (worth adding): a white-flash/impact "swoosh hit" for flash transitions, a second and third whoosh (a fast/short one), a second pop, and a soft notification "ding" for social-proof pop-ups.

## sfx/kit/: SFX Kit (Wyzowl), 320 sounds, CC0

Free for any use, including paid ads, no attribution. Source: https://github.com/wyzowl/sfx-kit

- Read `sfx/kit/GUIDE.md` (the "On screen → Sounds" table) and `sfx/kit/catalogue.md` to pick sounds.
- `sfx/kit/sounds.json` has every sound's sync point, level, intensity, `use_for` and `avoid_for`, so load it in code to place sounds precisely.
- 28 categories: interface (36), notifications (28), digital (20), writing-and-drawing (16), keyboard (15), booms-and-bass (15), logo-stings (14), risers-and-fallers (12), impacts (12), data (12, counters/charts), whooshes, swishes-and-zips, swipes, reverse-whooshes, pops, shimmers, money, time, celebration and more.
- All sounds are mastered to one loudness scale (peaks ≤ -3 dBTP), so they mix consistently.

How to choose: prefer the CSG sounds above when one fits; use the kit for variety (so no file is used more than twice per ad) and for moments the CSG set doesn't cover.
