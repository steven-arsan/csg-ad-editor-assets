# statics: tools for the `static-ad-creator` skill

| File | What it is |
|---|---|
| `statickit.py` | Render HTML ads to PNG and QA them (`setup`, `check`, `render`, `qa`, `mockup`). Run with no args for help. |
| `fonts/` | Extra fonts for statics (installed by `statickit.py setup` together with `../fonts/`). Licences in `fonts/licenses/`. |

## Extra fonts (in addition to `../fonts/INDEX.md`)

All free for commercial use, including paid ads. Use the CSS family name in `font-family`.

| CSS family | Weights / styles | Use for |
|---|---|---|
| `Playfair Display` | 400-900, Italic (variable) | Premium editorial headlines, med spa, accent italic word |
| `Cormorant Garamond` | 300-700, Italic (variable) | Elegant, light luxury headlines |
| `Kalam` | Regular, Bold | Handwritten sticky notes, marker-on-card native ads |
| `Caveat` | 400-700 (variable) | Casual handwriting, quick notes |
| `Permanent Marker` | Regular | Thick marker writing (whiteboard, mirror note, tattoo studio vibe) |

## Job layout

```
job/
  plan.json        batch plan (angles, formats, brief lines)
  ads/adNN.html    one self-contained ad per file, 1080x1920, text tagged with data-role
  img/             client photos, generated images, cut-outs
  out/             rendered PNGs, mockups/, meta_copy.md
  work/            angles.md, notes.md, dictionary.txt, gen/prompts/, measure/, qa/pass_N/
```

## Canvas

1080x1920. The 4:5 feed crop is y 285-1635: all key content goes there. Stories/Reels UI covers roughly
above y 250 and below y 1560, so keep the headline, offer and CTA above ~1560.
