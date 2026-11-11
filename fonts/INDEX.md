# Fonts index

All fonts here are free for commercial use, including text burned into paid ads. Licences are in `licenses/`.
Install before rendering: copy `fonts/*.ttf` and `fonts/*.otf` to `~/.fonts/` and run `fc-cache -f`.
In ASS subtitles, use the **Fontname** below and `\b0` (the weight is in the name). Use `\i1` only for fonts that list an italic.

| Fontname (use in ASS) | Weights / styles | Character | Use for |
|---|---|---|---|
| `Nimbus Sans` | Regular, Bold, Italic, Bold Italic | Helvetica clone (URW) | **First-frame text** (SOP: Helvetica Neue Regular, native Instagram look). Use Regular. If a licensed `Helvetica Neue` file is ever added here, prefer it. |
| `Inter`, `Inter Medium`, `Inter SemiBold`, `Inter Bold`*, `Inter ExtraBold`, `Inter Black` | 400-900 | Clean, neutral, very legible | Default captions for premium, B2B and medical/aesthetic. Sentence case, ExtraBold or Black |
| `Montserrat Medium`, `Montserrat SemiBold`, `Montserrat Bold`*, `Montserrat ExtraBold`, `Montserrat Black` (+ Italic for Bold, ExtraBold, Black) | 500-900 | Geometric, bold, social-native | The classic short-form caption look; punchy B2C |
| `Poppins Medium`, `Poppins SemiBold`, `Poppins Bold`*, `Poppins ExtraBold`, `Poppins Black` | 500-900 | Rounded geometric, friendly | Friendly B2C captions, lifestyle, beauty |
| `Anton` | Regular | Tall condensed, heavy | Big headline words, kinetic text, numbers. All caps |
| `Bebas Neue` | Regular | Condensed, caps-only | Headlines, labels, stat callouts |
| `Archivo Black` | Regular | Wide, ultra-heavy | Bold statements, big single words |
| `DM Serif Display` | Regular, Italic | High-contrast elegant serif | Keyword accent inside captions (e.g. one italic serif word), premium titles |
| `Instrument Serif` | Regular, Italic | Light, editorial serif | Elegant accents, editorial/premium look |

*For the Bold weight use the family name with `\b1` (e.g. `{\fnInter\b1}`), or for Montserrat/Poppins: `{\fnMontserrat\b1}`, `{\fnPoppins\b1}`.

How to choose: the reference videos decide the caption font. Pick the closest match here and name it in the edit report. If a reference uses a paid font (e.g. Proxima Nova, Helvetica Neue, The Bold Font), use the nearest free match: Proxima Nova → Montserrat; Helvetica Neue → Nimbus Sans or Inter; heavy condensed → Anton.
