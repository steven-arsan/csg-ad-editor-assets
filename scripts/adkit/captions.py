#!/usr/bin/env python3
"""Build work/captions.ass from the A-roll word timings and plan["captions"].

    python3 captions.py plan.json            # write captions.ass
    python3 captions.py plan.json --draft    # print a draft chunk list from the transcript to edit into the plan

plan["captions"] = {
  "words": "work/aroll.words.json",          # from transcribe.py work/aroll.mov
  "chunks": [{"w": 0, "text": "Med spa owners,"}, {"w": 3, "text": "[s]summer[/s] is here."}, {"w": 19, "text": "-"}],
      w    : index of the first word of the chunk (timing comes from that word)
      text : what was SAID (spelling/numbers fixed from the script). Markup:
             [s]..[/s] accent font (e.g. serif italic) in accent colour, [n]..[/n] accent colour only.
             "-" = no caption from this word (a break, e.g. under a full-screen card)
  "hide": [[15.3, 18.6]],                    # time ranges with no captions (full-screen scenes with their own text)
  "end": 29.35,                              # when the last caption ends
  "style": {"font": "Inter ExtraBold", "size": 70, "colour": "#FAF6F1",
            "accent_font": "DM Serif Display", "accent_size": 84, "accent_colour": "#B98A7C",
            "shadow_colour": "#2B2F3B", "shadow_opacity": 0.8, "shadow_blur": 7, "outline": 4,
            "spacing": 1.5, "y": 996, "pop": true}
}
Fonts must be installed (copy assets/fonts/* to ~/.fonts and run fc-cache -f). See fonts/INDEX.md for names.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ass_colour, ass_time, jp, load_plan  # noqa: E402

plan = load_plan(sys.argv[1])
C = plan["captions"]
W = json.load(open(jp(plan, C.get("words", "work/aroll.words.json"))))
ws = [w["s"] for w in W]

if "--draft" in sys.argv:
    out, cur, i0 = [], [], 0
    for i, w in enumerate(W):
        if not cur:
            i0 = i
        cur.append(w["w"])
        if len(cur) >= 4 or re.search(r"[.,!?;:]$", w["w"]):
            out.append({"w": i0, "text": " ".join(cur)}); cur = []
    if cur:
        out.append({"w": i0, "text": " ".join(cur)})
    print(json.dumps(out, indent=1))
    sys.exit()

S = {"font": "Inter ExtraBold", "size": 70, "colour": "#FAF6F1", "accent_font": "DM Serif Display", "accent_size": 84,
     "accent_colour": "#B98A7C", "shadow_colour": "#2B2F3B", "shadow_opacity": 0.8, "shadow_blur": 7, "outline": 4,
     "spacing": 1.5, "y": 996, "pop": True}
S.update(C.get("style", {}))
TXT, ACC, SHD = ass_colour(S["colour"]), ass_colour(S["accent_colour"]), ass_colour(S["shadow_colour"])
shadow_alpha = f"&H{int(255 * (1 - S['shadow_opacity'])):02X}&"


def markup(txt, shadow=False):
    s_on = rf"{{\fn{S['accent_font']}\i1\fs{S['accent_size']}" + ("" if shadow else rf"\c{ACC}") + "}"
    s_off = rf"{{\fn{S['font']}\i0\fs{S['size']}" + ("" if shadow else rf"\c{TXT}") + "}"
    txt = txt.replace("[s]", s_on).replace("[/s]", s_off)
    txt = txt.replace("[n]", "" if shadow else rf"{{\c{ACC}}}").replace("[/n]", "" if shadow else rf"{{\c{TXT}}}")
    return txt


head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{S['font']},{S['size']},{TXT.replace('&H', '&H00').rstrip('&')},{TXT.replace('&H', '&H00').rstrip('&')},&H00000000,&H00000000,0,0,0,0,100,100,{S['spacing']},0,1,0,0,5,96,96,0,1
Style: Shd,{S['font']},{S['size']},{SHD.replace('&H', '&H00').rstrip('&')},{SHD.replace('&H', '&H00').rstrip('&')},{SHD.replace('&H', '&H00').rstrip('&')},&H00000000,0,0,0,0,100,100,{S['spacing']},0,1,0,0,5,96,96,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
POP = r"\fscx90\fscy90\t(0,110,\fscx100\fscy100)\fad(50,0)" if S["pop"] else r"\fad(40,0)"
chunks = C["chunks"]
end_all = C.get("end", W[-1]["e"] + 0.3)
y = S["y"]
ev = []
for i, ch in enumerate(chunks):
    if ch["text"] == "-":
        continue
    s = 0.0 if i == 0 else ws[ch["w"]] - 0.03
    e = ws[chunks[i + 1]["w"]] - 0.03 if i + 1 < len(chunks) else end_all
    for a, b in C.get("hide", []):
        if s < a < e:
            e = a
        if a <= s < b:
            s = b
    if e - s < 0.2:
        continue
    pop = "" if i == 0 else POP
    ev.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Shd,,0,0,0,,"
              f"{{\\pos(542,{y + 4})\\blur{S['shadow_blur']}\\bord{S['outline']}\\3c{SHD}\\1a{shadow_alpha}\\3a{shadow_alpha}{pop}}}"
              f"{markup(ch['text'], True)}")
    ev.append(f"Dialogue: 1,{ass_time(s)},{ass_time(e)},Cap,,0,0,0,,{{\\pos(540,{y}){pop}}}{markup(ch['text'])}")
    plain = re.sub(r"\[/?[sn]\]", "", ch["text"])
    said = " ".join(W[k]["w"] for k in range(ch["w"], min(ch["w"] + 5, len(W))))
    print(f"{s:6.2f}-{e:6.2f}  {plain:40s} <said: {said}>")
out = os.path.join(plan["_dir"], "work", "captions.ass")
open(out, "w").write(head + "\n".join(ev) + "\n")
print("->", out)
