#!/usr/bin/env python3
"""Overlay helpers for the ad-video-editor skill.

Usage from Python (run from the repo root, or pass absolute paths):
    from overlay_kit import place_in_phone, proof_card, qa_overlay
    place_in_phone("shot.png", "phone.png", style="dark", width=640)
    proof_card("shot.png", "card.png", width=820)
    qa_overlay("frame.png", "frame_qa.png")

Command line:
    python3 overlay_kit.py build                      # regenerate overlays/*.png
    python3 overlay_kit.py phone SHOT OUT [dark|light] [width]
    python3 overlay_kit.py card SHOT OUT [width]
    python3 overlay_kit.py qa FRAME OUT

All outputs are RGBA PNGs with transparency, ready for ffmpeg `overlay`.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAYS = os.path.join(HERE, "..", "overlays")

# 9:16 canvas zones, from the CSG editing SOP (measured from its framing diagrams), in 1080x1920 pixels.
W, H = 1080, 1920
ZONES = {
    "face":      {"x": [96, 983], "y": [332, 917],   "colour": (255, 60, 60)},
    "captions":  {"x": [96, 983], "y": [929, 1063],  "colour": (0, 220, 255)},
    "elements":  {"x": [96, 860], "y": [1075, 1507], "colour": (60, 220, 60)},
}
DEAD = {"top": [0, 290], "bottom": [1630, 1920], "right_buttons": {"x": [860, 1080], "y": [1075, 1630]}}
RATIO_SAFE = {"1x1": [420, 1500], "4x5": [285, 1635]}

# Phone frame geometry (generic, unbranded), drawn at 2x for smooth edges, then downscaled.
PHONE = {"w": 1000, "h": 2040, "body_r": 150, "bezel": 30, "screen_r": 122}


def _font(size):
    for f in ("Inter-Bold.ttf", "NimbusSans-Bold.otf"):
        p = os.path.join(HERE, "..", "fonts", f)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _rounded_mask(size, r, scale=4):
    big = Image.new("L", (size[0] * scale, size[1] * scale), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, big.width - 1, big.height - 1], r * scale, fill=255)
    return big.resize(size, Image.LANCZOS)


def build_safe_zones():
    os.makedirs(OVERLAYS, exist_ok=True)
    # 1) Labelled reference template (opaque, for humans).
    ref = Image.new("RGB", (W, H), (12, 12, 12))
    d = ImageDraw.Draw(ref)
    for name, (y0, y1) in [("TOP DEAD ZONE (profile name)", DEAD["top"]), ("BOTTOM DEAD ZONE (ad caption, CTA)", DEAD["bottom"])]:
        d.rectangle([0, y0, W, y1], fill=(90, 20, 20))
        d.text((24, y0 + 20), name, fill=(255, 255, 255), font=_font(30))
    rb = DEAD["right_buttons"]
    d.rectangle([rb["x"][0], rb["y"][0], rb["x"][1], rb["y"][1]], fill=(70, 20, 20))
    d.text((rb["x"][0] + 10, rb["y"][0] + 10), "SIDE\nBUTTONS", fill=(255, 255, 255), font=_font(26))
    for name, z in ZONES.items():
        d.rectangle([z["x"][0], z["y"][0], z["x"][1], z["y"][1]], outline=z["colour"], width=6)
        d.text((z["x"][0] + 14, z["y"][0] + 12), name.upper(), fill=z["colour"], font=_font(34))
    for name, (y0, y1) in RATIO_SAFE.items():
        d.line([0, y0, W, y0], fill=(180, 120, 255), width=3)
        d.line([0, y1, W, y1], fill=(180, 120, 255), width=3)
        d.text((W - 170, y0 - 32), f"{name} safe", fill=(180, 120, 255), font=_font(26))
    ref.save(os.path.join(OVERLAYS, "safezone_9x16_reference.png"))

    # 2) Transparent QA overlay (draw over rendered frames to check placement).
    qa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(qa)
    d.rectangle([0, DEAD["top"][0], W, DEAD["top"][1]], fill=(255, 0, 0, 60))
    d.rectangle([0, DEAD["bottom"][0], W, DEAD["bottom"][1]], fill=(255, 0, 0, 60))
    d.rectangle([rb["x"][0], rb["y"][0], rb["x"][1], rb["y"][1]], fill=(255, 0, 0, 45))
    for name, z in ZONES.items():
        c = z["colour"]
        d.rectangle([z["x"][0], z["y"][0], z["x"][1], z["y"][1]], fill=c + (28,), outline=c + (200,), width=4)
        d.text((z["x"][0] + 12, z["y"][0] + 10), name, fill=c + (230,), font=_font(30))
    qa.save(os.path.join(OVERLAYS, "safezone_9x16_qa.png"))

    with open(os.path.join(OVERLAYS, "safezones.json"), "w") as f:
        json.dump({"canvas": [W, H], "zones": {k: {"x": v["x"], "y": v["y"]} for k, v in ZONES.items()},
                   "dead": DEAD, "ratio_safe_y": RATIO_SAFE}, f, indent=1)


def build_phone(style):
    s = 2
    pw, ph = PHONE["w"] * s, PHONE["h"] * s
    body_col = (28, 28, 30, 255) if style == "dark" else (232, 232, 236, 255)
    edge_col = (70, 70, 74, 255) if style == "dark" else (190, 190, 196, 255)
    img = Image.new("RGBA", (pw + 16 * s, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox = 8 * s
    # side buttons
    for x0, y0, h in [(ox - 6 * s, 420 * s, 120 * s), (ox - 6 * s, 580 * s, 120 * s), (ox + pw - 2 * s, 520 * s, 190 * s)]:
        d.rounded_rectangle([x0, y0, x0 + 8 * s, y0 + h], 4 * s, fill=edge_col)
    # body with a thin metallic edge
    d.rounded_rectangle([ox, 0, ox + pw - 1, ph - 1], PHONE["body_r"] * s, fill=edge_col)
    d.rounded_rectangle([ox + 5 * s, 5 * s, ox + pw - 1 - 5 * s, ph - 1 - 5 * s], (PHONE["body_r"] - 5) * s, fill=body_col)
    # screen cut-out (transparent)
    b = PHONE["bezel"] * s
    screen = [ox + b, b, ox + pw - 1 - b, ph - 1 - b]
    hole = Image.new("L", img.size, 0)
    ImageDraw.Draw(hole).rounded_rectangle(screen, PHONE["screen_r"] * s, fill=255)
    alpha = img.getchannel("A")
    alpha.paste(0, mask=hole)
    img.putalpha(alpha)
    # pill-shaped camera cut-out at the top of the screen
    d = ImageDraw.Draw(img)
    pill_w, pill_h = 250 * s, 72 * s
    cx = ox + pw // 2
    d.rounded_rectangle([cx - pill_w // 2, b + 26 * s, cx + pill_w // 2, b + 26 * s + pill_h], pill_h // 2, fill=(0, 0, 0, 255))
    out = img.resize((img.width // s, img.height // s), Image.LANCZOS)
    out.save(os.path.join(OVERLAYS, f"phone_frame_{style}.png"))
    meta = {"size": list(out.size),
            "screen": {"x": 8 + PHONE["bezel"], "y": PHONE["bezel"],
                       "w": PHONE["w"] - 2 * PHONE["bezel"], "h": PHONE["h"] - 2 * PHONE["bezel"],
                       "radius": PHONE["screen_r"]},
            "camera_pill": {"y": PHONE["bezel"] + 26, "h": 72, "w": 250}}
    with open(os.path.join(OVERLAYS, "phone_frame.json"), "w") as f:
        json.dump(meta, f, indent=1)


def _shadow(rgba, blur=40, offset=(0, 24), opacity=110, pad=80):
    w, h = rgba.size
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", rgba.size, (0, 0, 0, opacity))
    sh.putalpha(Image.eval(rgba.getchannel("A"), lambda a: a * opacity // 255))
    canvas.paste(sh, (pad + offset[0], pad + offset[1]), sh)
    canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(rgba, (pad, pad))
    return canvas


def place_in_phone(shot, out, style="dark", width=640, fit="cover", shadow=True):
    """Put a screenshot inside the phone frame. width = final phone width in px on the 1080 canvas."""
    meta = json.load(open(os.path.join(OVERLAYS, "phone_frame.json")))
    frame = Image.open(os.path.join(OVERLAYS, f"phone_frame_{style}.png")).convert("RGBA")
    sc = meta["screen"]
    src = Image.open(shot).convert("RGBA")
    if fit == "cover":
        r = max(sc["w"] / src.width, sc["h"] / src.height)
        src = src.resize((round(src.width * r), round(src.height * r)), Image.LANCZOS)
        l = (src.width - sc["w"]) // 2
        t = 0 if src.height > sc["h"] * 1.15 else (src.height - sc["h"]) // 2  # tall screenshots: keep the top
        src = src.crop((l, t, l + sc["w"], t + sc["h"]))
    else:
        r = min(sc["w"] / src.width, sc["h"] / src.height)
        src = src.resize((round(src.width * r), round(src.height * r)), Image.LANCZOS)
        bg = Image.new("RGBA", (sc["w"], sc["h"]), (255, 255, 255, 255))
        bg.alpha_composite(src, ((sc["w"] - src.width) // 2, (sc["h"] - src.height) // 2))
        src = bg
    base = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    src.putalpha(_rounded_mask(src.size, sc["radius"]))
    base.alpha_composite(src, (sc["x"], sc["y"]))
    base.alpha_composite(frame)
    r = width / base.width
    base = base.resize((width, round(base.height * r)), Image.LANCZOS)
    if shadow:
        base = _shadow(base, blur=int(30 * r * 1.6), offset=(0, int(30 * r * 1.6)), pad=int(90 * r * 1.6))
    base.save(out)
    return out


def proof_card(shot, out, width=820, radius=36, border=None, shadow=True):
    """Screenshot as a clean rounded card with soft shadow. border=(r,g,b) adds a thin brand-colour edge."""
    src = Image.open(shot).convert("RGBA")
    r = width / src.width
    src = src.resize((width, round(src.height * r)), Image.LANCZOS)
    if border:
        bw = 6
        framed = Image.new("RGBA", (src.width + 2 * bw, src.height + 2 * bw), tuple(border) + (255,))
        framed.alpha_composite(src, (bw, bw))
        src = framed
    src.putalpha(_rounded_mask(src.size, radius))
    (_shadow(src) if shadow else src).save(out)
    return out


def qa_overlay(frame, out):
    """Draw the safe-zone QA overlay on top of a rendered 1080x1920 frame."""
    f = Image.open(frame).convert("RGBA").resize((W, H))
    f.alpha_composite(Image.open(os.path.join(OVERLAYS, "safezone_9x16_qa.png")).convert("RGBA"))
    f.convert("RGB").save(out)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build_safe_zones()
        build_phone("dark")
        build_phone("light")
        print("built overlays in", os.path.normpath(OVERLAYS))
    elif cmd == "phone":
        place_in_phone(sys.argv[2], sys.argv[3], *(sys.argv[4:5] or ["dark"]), *([int(sys.argv[5])] if len(sys.argv) > 5 else []))
    elif cmd == "card":
        proof_card(sys.argv[2], sys.argv[3], *([int(sys.argv[4])] if len(sys.argv) > 4 else []))
    elif cmd == "qa":
        qa_overlay(sys.argv[2], sys.argv[3])
