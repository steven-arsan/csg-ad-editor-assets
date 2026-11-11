# Overlays index

Built by `scripts/overlay_kit.py` (run `python3 scripts/overlay_kit.py build` to regenerate). All coordinates are on the 1080x1920 9:16 canvas.

| File | What it is | Use |
|---|---|---|
| `safezone_9x16_reference.png` | Labelled map of every zone (opaque) | For humans and for checking placement decisions |
| `safezone_9x16_qa.png` | Transparent tinted zones | QA: draw over rendered frames (`overlay_kit.py qa FRAME OUT`) and check faces, captions and elements sit in their zones and nothing lands in the red dead zones |
| `safezones.json` | Zone coordinates as data | Load in code when positioning: face y 332-917, captions y 929-1063, elements x 96-860 / y 1075-1507, dead zones y<290 and y>1630, side buttons x>860 from y 1075 |
| `phone_frame_dark.png`, `phone_frame_light.png` | Generic, unbranded phone frame (transparent screen) | Proof screenshots, app screens, DMs, reviews. Pick dark or light to contrast the footage |
| `phone_frame.json` | Screen position and corner radius inside the frame | Used by `place_in_phone` |

## Helpers (`scripts/overlay_kit.py`)

```python
import sys; sys.path.insert(0, "assets/scripts")
from overlay_kit import place_in_phone, proof_card, qa_overlay
place_in_phone("shot.png", "work/phone.png", style="dark", width=640)   # screenshot in a phone, soft shadow
proof_card("shot.png", "work/card.png", width=820, border=(30, 90, 220))  # rounded card, optional brand-colour edge
qa_overlay("work/frame_0012.png", "work/frame_0012_qa.png")               # safe-zone check
```

- `place_in_phone`: `fit="cover"` fills the screen (tall screenshots keep their top); `fit="contain"` shows the whole image on white.
- Outputs are transparent PNGs with the shadow included, so position them with ffmpeg `overlay` and animate (pop in from 90% scale, ~5 frames).
- Keep overlays inside the elements zone, or full-screen if they need to cover the speaker. Max 5s on screen.

Generated per edit, not stored here: film grain (ffmpeg `noise=alls=6:allf=t`, subtle), highlight strokes, counters, stat cards, kinetic text (built in code to the brand colours).
