"""Ad 1 CSG Batch 1: job-specific code graphics (ported from run 1 to the adkit python-layer format)."""
import sys, json, math, subprocess, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FPS, WD, HT = 30, 1080, 1920
F = os.path.expanduser("~/.fonts/")
_fc = {}
def font(name, size):
    k = (name, size)
    if k not in _fc:
        path = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf" if name == "emoji" else F + name
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]
INTER_XB, INTER_B, INTER_SB, INTER_M = "Inter-ExtraBold.ttf", "Inter-Bold.ttf", "Inter-SemiBold.ttf", "Inter-Medium.ttf"
SERIF, SERIF_I, NIMBUS = "DMSerifDisplay-Regular.ttf", "DMSerifDisplay-Italic.ttf", "NimbusSans-Regular.otf"

# palette
WHITE = (250, 246, 241); NUDE = (232, 218, 203); BLUSH = (241, 216, 209)
COCOA = (59, 47, 43); ROSE = (185, 138, 124); MUTED = (139, 120, 112); PURE = (255, 255, 255)
def a(c, al): return (*c, int(al))

# ---------- easing / helpers ----------
def clamp(x, lo=0.0, hi=1.0): return max(lo, min(hi, x))
def ease_out(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_in(x): x = clamp(x); return x ** 3
def ease_back(x, s=1.4):
    x = clamp(x); x -= 1; return x * x * ((s + 1) * x + s) + 1
def prog(t, t0, dur): return clamp((t - t0) / dur)

def card(w, h, r=34, fill=PURE, border=None, shadow=True, sh_alpha=60, sh_blur=22, sh_dy=14):
    """Rounded card with soft cocoa shadow. Returns (img, pad)."""
    pad = 60 if shadow else 0
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        m = Image.new("L", img.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([pad, pad + sh_dy, pad + w, pad + h + sh_dy], r, fill=sh_alpha)
        m = m.filter(ImageFilter.GaussianBlur(sh_blur))
        sh = Image.new("RGBA", img.size, (*COCOA, 0)); sh.putalpha(m)
        img = Image.alpha_composite(img, sh)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([pad, pad, pad + w, pad + h], r, fill=fill, outline=border, width=2 if border else 0)
    return img, pad

def place(frame, img, x, y, scale=1.0, alpha=1.0, anchor="tl"):
    """Composite img onto frame. (x,y)=top-left (or centre if anchor='c') of the unscaled image."""
    if alpha <= 0.003: return
    w, h = img.size
    if abs(scale - 1) > 0.002:
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        im = img.resize((nw, nh), Image.BICUBIC)
        if anchor == "c": x, y = x - nw / 2, y - nh / 2
        else: x, y = x + (w - nw) / 2, y + (h - nh) / 2
    else:
        im = img
        if anchor == "c": x, y = x - w / 2, y - h / 2
    if alpha < 0.997:
        im = im.copy(); al = im.getchannel("A").point(lambda v: int(v * alpha)); im.putalpha(al)
    frame.alpha_composite(im, dest=(int(round(x)), int(round(y)))) if x >= 0 and y >= 0 and x + im.width <= WD and y + im.height <= HT else _safe_comp(frame, im, int(round(x)), int(round(y)))

def _safe_comp(frame, im, x, y):
    l, t = max(0, -x), max(0, -y)
    r, b = min(im.width, WD - x), min(im.height, HT - y)
    if r <= l or b <= t: return
    frame.alpha_composite(im.crop((l, t, r, b)), dest=(x + l, y + t))

def text_w(txt, f): return f.getlength(txt)

def check_mark(d, cx, cy, s, col, width=5):
    d.line([(cx - s * 0.45, cy + s * 0.02), (cx - s * 0.12, cy + s * 0.32), (cx + s * 0.48, cy - s * 0.3)], fill=col, width=width, joint="curve")

def pop_alpha(t, t_in, t_out, fin=0.17, fout=0.15):
    """returns (alpha, scale) for a pop-in/out element"""
    if t < t_in or t > t_out: return 0, 1
    pi = prog(t, t_in, fin); po = prog(t, t_out - fout, fout)
    al = ease_out(pi) * (1 - ease_in(po))
    sc = 0.9 + 0.1 * ease_back(pi, 1.2) - 0.04 * po
    return al, sc

# ---------- word timings ----------

# =====================================================================
# 1. First-frame label (0 - 6.0s): native IG style, per-line white bubbles, Nimbus Sans, colour emoji
def build_label():
    f = font(NIMBUS, 62)
    lines = [("Med spa owners ", True), ("summer could be your", False), ("best month yet", False)]
    em = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(em).text((10, 10), "\U0001F447", font=font("emoji", 109), embedded_color=True)
    em = em.crop(em.getbbox()).resize((60, 60), Image.LANCZOS)
    lh, padx, pady = 82, 26, 12
    widths = [text_w(t, f) + (64 if e else 0) for t, e in lines]
    Wm = int(max(widths) + 2 * padx + 20); H = lh * len(lines) + 40
    img = Image.new("RGBA", (Wm, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for i, ((t, e), w) in enumerate(zip(lines, widths)):
        x0 = (Wm - w) / 2 - padx; y0 = 10 + i * (lh - 4)
        d.rounded_rectangle([x0, y0, x0 + w + 2 * padx, y0 + lh], 20, fill=(255, 255, 255, 255))
    for i, ((t, e), w) in enumerate(zip(lines, widths)):
        x = (Wm - w) / 2; y = 10 + i * (lh - 4) + lh / 2
        d.text((x, y), t, font=f, fill=(0, 0, 0, 255), anchor="lm")
        if e: img.alpha_composite(em, dest=(int(x + text_w(t, f)), int(y - 31)))
    return img
LABEL = build_label()

def draw_label(fr, t):
    if t > 6.0: return
    al = 1 - prog(t, 5.87, 0.13)
    place(fr, LABEL, (WD - LABEL.width) / 2, 300, alpha=al)

# =====================================================================
# 2. Revenue counter card (2.72 - 5.85)
CW, CH_ = 764, 380
CNT_BG, CNT_PAD = card(CW, CH_)
def draw_counter(fr, t):
    t_in, t_out = ws[11] - 0.03, ws[19] - 0.05
    al, sc = pop_alpha(t, t_in, t_out)
    if al <= 0: return
    img = CNT_BG.copy(); d = ImageDraw.Draw(img); p = CNT_PAD
    d.text((p + 44, p + 40), "EXTRA MONTHLY REVENUE", font=font(INTER_SB, 26), fill=(*MUTED, 255))
    # numbers
    l = ease_out(prog(t, ws[12], 0.55)) * 20
    r_on = t >= ws[14] - 0.05
    r = 20 + ease_out(prog(t, ws[15] - 0.05, 0.6)) * 30
    fN = font(SERIF, 108)
    txt_l = f"${int(round(l))}K"
    x = p + 40; y = p + 84
    d.text((x, y), "+", font=fN, fill=(*ROSE, 255)); x += text_w("+", fN) + 6
    d.text((x, y), txt_l, font=fN, fill=(*COCOA, 255)); x += text_w("$20K", fN) + 16
    if r_on:
        ra = ease_out(prog(t, ws[14] - 0.05, 0.15))
        d.text((x, y), "–", font=fN, fill=(*MUTED, int(255 * ra))); x += text_w("–", fN) + 16
        d.text((x, y), f"${int(round(r))}K", font=fN, fill=(*ROSE, int(255 * ra)))
    # bars
    bx, by, bw, gap, base = p + 44, p + 330, 74, 22, 120
    for i in range(7):
        g = ease_out(prog(t, t_in + 0.1 + i * 0.09, 0.5))
        target = 0.22 + 0.13 * i
        hh = base * target * g if i < 5 else base * target * ease_out(prog(t, ws[15] + (i - 5) * 0.1, 0.45))
        col = ROSE if i >= 5 else NUDE
        if hh > 2: d.rounded_rectangle([bx + i * (bw + gap), by - hh, bx + i * (bw + gap) + bw, by], 10, fill=(*col, 255))
    d.text((p + CW - 44, p + 40), "PER MONTH", font=font(INTER_SB, 26), fill=(*ROSE, 255), anchor="ra")
    place(fr, img, 96 - p + (764 - CW) / 2, 1090 - p, scale=sc, alpha=al)

# =====================================================================
# 3. Three steps card (7.78 - 15.30)
SW, SH = 764, 410
STEP_BG, SP = card(SW, SH)
STEPS = ["Ads", "Leads", "Qualify"]
T_S1, T_S2, T_S3, T_SEND = ws[27] - 0.03, ws[33] - 0.03, ws[37] - 0.03, ws[51] - 0.04

def stepper(d, p, active, t, t_act):
    x = p + 36; y = p + 34
    f = font(INTER_B, 28)
    for i, name in enumerate(STEPS):
        w = 56 + text_w(name, f) + 34
        if i < active: fill, tc, oc = (*BLUSH, 255), COCOA, None
        elif i == active:
            k = ease_out(prog(t, t_act, 0.2))
            fill = tuple(int(BLUSH[j] + (ROSE[j] - BLUSH[j]) * k) for j in range(3)) + (255,); tc = PURE; oc = None
        else: fill, tc, oc = (255, 255, 255, 255), MUTED, (*NUDE, 255)
        d.rounded_rectangle([x, y, x + w, y + 56], 28, fill=fill, outline=oc, width=2)
        cx, cy = x + 30, y + 28
        if i < active:
            d.ellipse([cx - 15, cy - 15, cx + 15, cy + 15], fill=(*ROSE, 255)); check_mark(d, cx, cy, 18, PURE, 4)
        else:
            d.text((cx, cy), str(i + 1), font=font(INTER_XB, 26), fill=(*tc, 255), anchor="mm")
        d.text((x + 52, cy), name, font=f, fill=(*tc, 255), anchor="lm")
        x += w + 14
        if i < 2:
            d.line([(x - 10, cy), (x - 4, cy)], fill=(*NUDE, 255), width=3)

def step1(img, d, p, t):
    # mini ad mockup
    x0, y0 = p + 36, p + 120
    k = ease_out(prog(t, T_S1 + 0.08, 0.3))
    # creative tile
    tile = Image.new("RGBA", (230, 250)); td = ImageDraw.Draw(tile)
    for yy in range(250):
        c = tuple(int(BLUSH[j] + (ROSE[j] - BLUSH[j]) * yy / 250) for j in range(3)); td.line([(0, yy), (230, yy)], fill=(*c, 255))
    td.text((115, 110), "Summer", font=font(SERIF_I, 52), fill=(*PURE, 255), anchor="mm")
    td.text((115, 158), "glow", font=font(SERIF_I, 52), fill=(*PURE, 255), anchor="mm")
    m = Image.new("L", tile.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, 229, 249], 22, fill=255); tile.putalpha(m)
    img.alpha_composite(tile, dest=(int(x0), int(y0 + (1 - k) * 30)))
    tx = x0 + 262
    d.ellipse([tx, y0 + 4, tx + 44, y0 + 48], fill=(*BLUSH, 255))
    d.text((tx + 58, y0 + 8), "Your Med Spa", font=font(INTER_B, 26), fill=(*COCOA, 255))
    d.text((tx + 58, y0 + 38), "Sponsored", font=font(INTER_M, 21), fill=(*MUTED, 255))
    d.text((tx, y0 + 82), "Book your summer", font=font(INTER_SB, 27), fill=(*COCOA, 255))
    d.text((tx, y0 + 116), "consult today", font=font(INTER_SB, 27), fill=(*COCOA, 255))
    d.rounded_rectangle([tx, y0 + 170, tx + 200, y0 + 222], 26, fill=(*COCOA, 255))
    d.text((tx + 100, y0 + 196), "Book now", font=font(INTER_B, 24), fill=(*PURE, 255), anchor="mm")
    # live chip
    pulse = 0.5 + 0.5 * math.sin(t * 7)
    cx = tx + 250
    d.rounded_rectangle([cx, y0 + 170, cx + 150, y0 + 222], 26, fill=(*BLUSH, 255))
    d.ellipse([cx + 20, y0 + 188, cx + 36, y0 + 204], fill=(*ROSE, int(150 + 105 * pulse)))
    d.text((cx + 48, y0 + 196), "Live", font=font(INTER_B, 24), fill=(*COCOA, 255), anchor="lm")

LEADS = [("Lip filler consult", 0.0), ("Laser hair removal", 0.22), ("Anti-wrinkle consult", 0.44)]
def step2(img, d, p, t):
    x0, y0 = p + 36, p + 120
    for i, (name, dl) in enumerate(LEADS):
        k = ease_out(prog(t, T_S2 + 0.05 + dl, 0.25))
        if k <= 0: continue
        y = y0 + i * 84 + (1 - k) * 24
        al = int(255 * k)
        d.rounded_rectangle([x0, y, x0 + 692, y + 70], 20, fill=(*WHITE, al), outline=(*NUDE, al), width=2)
        d.ellipse([x0 + 16, y + 13, x0 + 60, y + 57], fill=(*ROSE, al))
        d.text((x0 + 38, y + 34), "+", font=font(INTER_XB, 32), fill=(*PURE, al), anchor="mm")
        d.text((x0 + 78, y + 35), "New lead", font=font(INTER_B, 27), fill=(*COCOA, al), anchor="lm")
        d.text((x0 + 210, y + 35), "· " + name, font=font(INTER_M, 25), fill=(*MUTED, al), anchor="lm")
        d.text((x0 + 670, y + 35), "now", font=font(INTER_M, 22), fill=(*MUTED, al), anchor="rm")

CHECKS = [("Finances", 47), ("Timeline", 48), ("Needs", 50)]
def step3(img, d, p, t):
    x0, y0 = p + 36, p + 118
    # call row
    d.rounded_rectangle([x0, y0, x0 + 692, y0 + 78], 22, fill=(*WHITE, 255), outline=(*NUDE, 255), width=2)
    cx, cy = x0 + 40, y0 + 39
    ring = (t * 1.6) % 1
    d.ellipse([cx - 22 - 14 * ring, cy - 22 - 14 * ring, cx + 22 + 14 * ring, cy + 22 + 14 * ring], outline=(*ROSE, int(160 * (1 - ring))), width=3)
    d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=(*ROSE, 255))
    # handset glyph: simple rounded bar rotated look
    d.arc([cx - 11, cy - 11, cx + 11, cy + 11], 200, 340, fill=PURE, width=6)
    qualified = t >= ws[50] + 0.05
    d.text((x0 + 82, cy), "Qualified lead" if qualified else "Calling new lead…", font=font(INTER_B, 27), fill=(*COCOA, 255), anchor="lm")
    secs = int(max(0, t - T_S3) * 1.9) + 4
    if qualified:
        k = ease_back(prog(t, ws[50] + 0.05, 0.2))
        w = 150 * k
        d.rounded_rectangle([x0 + 672 - w, cy - 24, x0 + 672, cy + 24], 24, fill=(*ROSE, 255))
        if k > 0.7:
            check_mark(d, x0 + 672 - w + 30, cy, 18, PURE, 4)
            d.text((x0 + 672 - w + 50, cy), "Booked", font=font(INTER_B, 23), fill=(*PURE, 255), anchor="lm")
    else:
        d.text((x0 + 672, cy), f"00:{secs:02d}", font=font(INTER_SB, 25), fill=(*MUTED, 255), anchor="rm")
    # checklist
    for i, (name, wi) in enumerate(CHECKS):
        y = y0 + 102 + i * 60
        on = ease_back(prog(t, ws[wi] - 0.02, 0.18))
        ccx, ccy = x0 + 40, y + 24
        d.ellipse([ccx - 19, ccy - 19, ccx + 19, ccy + 19], outline=(*NUDE, 255), width=3, fill=(255, 255, 255, 255))
        if on > 0:
            r = 19 * on
            d.ellipse([ccx - r, ccy - r, ccx + r, ccy + r], fill=(*ROSE, 255))
            if on > 0.6: check_mark(d, ccx, ccy, 20, PURE, 4)
        tc = COCOA if on > 0 else MUTED
        d.text((x0 + 82, ccy), name, font=font(INTER_B if on > 0 else INTER_M, 28), fill=(*tc, 255), anchor="lm")
        # progress line
        d.rounded_rectangle([x0 + 260, ccy - 4, x0 + 672, ccy + 4], 4, fill=(*BLUSH, 255))
        if on > 0: d.rounded_rectangle([x0 + 260, ccy - 4, x0 + 260 + 412 * clamp(on), ccy + 4], 4, fill=(*ROSE, 255))

def draw_steps(fr, t):
    if t < T_S1 or t > T_SEND: return
    # which step + swap animation (slide content); card itself pops in/out
    if t < T_S2: active, t_act, fn = 0, T_S1, step1
    elif t < T_S3: active, t_act, fn = 1, T_S2, step2
    else: active, t_act, fn = 2, T_S3, step3
    al, sc = pop_alpha(t, T_S1, T_SEND)
    img = STEP_BG.copy(); d = ImageDraw.Draw(img)
    stepper(d, SP, active, t, t_act)
    content = Image.new("RGBA", img.size, (0, 0, 0, 0)); cd = ImageDraw.Draw(content)
    fn(content, cd, SP, t)
    k = ease_out(prog(t, t_act, 0.22)) if active > 0 else 1
    off = int((1 - k) * 60)
    cm = content.crop((0, 0, content.width - off, content.height)) if off else content
    if k < 1:
        al_c = cm.getchannel("A").point(lambda v: int(v * k)); cm.putalpha(al_c)
    img.alpha_composite(cm, dest=(off, 0))
    # card swap bump
    bump = 1 + 0.03 * math.sin(math.pi * prog(t, t_act, 0.2)) if active > 0 else 1
    place(fr, img, 96 - SP, 1085 - SP, scale=sc * bump, alpha=al)

# =====================================================================
# 4. Full-screen calendar scene (15.30 - 18.57)
T_CAL0, T_CAL1 = ws[51] - 0.05, ws[62] - 0.04
def bg_gradient():
    g = np.zeros((HT, WD, 3), np.float32)
    yy = np.linspace(0, 1, HT)[:, None]
    for j in range(3): g[:, :, j] = WHITE[j] * (1 - yy) + BLUSH[j] * yy
    xx, yv = np.meshgrid(np.linspace(-1, 1, WD), np.linspace(-1, 1, HT))
    glow = np.exp(-((xx + 0.3) ** 2 + (yv + 0.45) ** 2) / 0.35)[:, :, None]
    g = g * (1 - 0.25 * glow) + np.array(PURE, np.float32) * 0.25 * glow
    return Image.fromarray(g.clip(0, 255).astype(np.uint8)).convert("RGBA")
BG = bg_gradient()

CAL_LINES = [[(51, "Only"), (52, "the"), (53, "qualified*"), (54, "patients")],
             [(55, "will"), (56, "get"), (57, "booked"), (58, "directly")],
             [(59, "into"), (60, "your"), (61, "calendar.*")]]
def headline(img, lines, t, y0, size=66, lh=86, x0=None):
    d = ImageDraw.Draw(img)
    fs, fa = font(INTER_XB, size), font(SERIF_I, int(size * 1.2))
    for li, words in enumerate(lines):
        parts = [(w.rstrip("*"), w.endswith("*"), wi) for wi, w in words]
        widths = [text_w(w, fa if acc else fs) for w, acc, _ in parts]
        tot = sum(widths) + 18 * (len(parts) - 1)
        x = (WD - tot) / 2 if x0 is None else x0
        y = y0 + li * lh
        for (w, acc, wi), ww in zip(parts, widths):
            k = ease_out(prog(t, ws[wi] - 0.04, 0.16))
            if k > 0:
                col = ROSE if acc else COCOA
                d.text((x, y + (1 - k) * 18), w, font=fa if acc else fs, fill=(*col, int(255 * k)), anchor="ls")
            x += ww + 18

CAL_W, CAL_H = 764, 740
CAL_BG, CP = card(CAL_W, CAL_H, r=40)
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
HOURS = ["9 AM", "10 AM", "11 AM", "12 PM", "1 PM", "2 PM", "3 PM"]
TILES = [(0, 1), (2, 0), (1, 3), (3, 2), (4, 1), (0, 4), (2, 5), (3, 5), (1, 6), (4, 4)]
def draw_calendar(fr, t):
    if t < T_CAL0 or t >= T_CAL1: return
    k = ease_out(prog(t, T_CAL0, 0.2))
    scene = BG.copy()
    headline(scene, CAL_LINES, t, 420, size=58, lh=78)
    img = CAL_BG.copy(); d = ImageDraw.Draw(img); p = CP
    d.text((p + 40, p + 46), "This week", font=font(INTER_XB, 36), fill=(*COCOA, 255), anchor="ls")
    nb = sum(1 for i in range(len(TILES)) if t >= ws[57] - 0.05 + i * 0.12)
    d.rounded_rectangle([p + CAL_W - 290, p + 14, p + CAL_W - 36, p + 62], 24, fill=(*BLUSH, 255))
    d.text((p + CAL_W - 163, p + 38), f"{nb} booked", font=font(INTER_B, 25), fill=(*COCOA, 255), anchor="mm")
    gx, gy = p + 130, p + 110; cw, rh = (CAL_W - 130 - 30) / 5, 86
    for i, dn in enumerate(DAYS):
        d.text((gx + i * cw + cw / 2, gy - 12), dn, font=font(INTER_SB, 25), fill=(*MUTED, 255), anchor="ms")
    for r, hn in enumerate(HOURS):
        y = gy + r * rh
        d.text((p + 40, y + rh / 2), hn, font=font(INTER_M, 22), fill=(*MUTED, 255), anchor="lm")
        d.line([(gx, y), (gx + 5 * cw, y)], fill=(*NUDE, 255), width=2)
    d.line([(gx, gy + 7 * rh), (gx + 5 * cw, gy + 7 * rh)], fill=(*NUDE, 255), width=2)
    for i, (c, r) in enumerate(TILES):
        kk = ease_back(prog(t, ws[57] - 0.05 + i * 0.12, 0.2), 1.6)
        if kk <= 0: continue
        x1, y1 = gx + c * cw + 6, gy + r * rh + 6
        tw, th = cw - 12, rh - 12
        cxx, cyy = x1 + tw / 2, y1 + th / 2
        sw, shh = tw * kk, th * kk
        d.rounded_rectangle([cxx - sw / 2, cyy - shh / 2, cxx + sw / 2, cyy + shh / 2], 14, fill=(*BLUSH, 255))
        if kk > 0.8:
            d.rounded_rectangle([x1, y1, x1 + 7, y1 + th], 3, fill=(*ROSE, 255))
            d.text((x1 + 16, y1 + 26), "Qualified", font=font(INTER_B, 18), fill=(*COCOA, 255), anchor="lm")
            d.text((x1 + 18, y1 + 52), "consult", font=font(INTER_M, 18), fill=(*MUTED, 255), anchor="lm")
    scene.alpha_composite(img, dest=(96 - p, 640 - p))
    # swipe up in
    yoff = int((1 - k) * HT * 0.35)
    if k < 1:
        al = scene.getchannel("A").point(lambda v: int(v * k)); scene.putalpha(al)
    _safe_comp(fr, scene, 0, yoff)

# =====================================================================
# 5. Appointment notification (show up) 19.13 - 20.18
NW, NH = 764, 150
N_BG, NP = card(NW, NH, r=36, fill=(255, 255, 255, 245))
def draw_notif(fr, t):
    t_in, t_out = ws[68] - 0.06, ws[73] - 0.06
    al, sc = pop_alpha(t, t_in, t_out)
    if al <= 0: return
    img = N_BG.copy(); d = ImageDraw.Draw(img); p = NP
    d.rounded_rectangle([p + 30, p + 33, p + 114, p + 117], 22, fill=(*ROSE, 255))
    d.rounded_rectangle([p + 30, p + 33, p + 114, p + 56], 10, fill=(*COCOA, 255))
    d.rectangle([p + 30, p + 46, p + 114, p + 56], fill=(*ROSE, 255))
    d.text((p + 72, p + 88), "14", font=font(INTER_XB, 34), fill=(*PURE, 255), anchor="mm")
    d.text((p + 140, p + 50), "CALENDAR", font=font(INTER_SB, 21), fill=(*MUTED, 255), anchor="lm")
    d.text((p + NW - 34, p + 50), "now", font=font(INTER_M, 21), fill=(*MUTED, 255), anchor="rm")
    d.text((p + 140, p + 92), "New patient consult · 10:30 AM", font=font(INTER_B, 28), fill=(*COCOA, 255), anchor="lm")
    place(fr, img, 96 - p, 1100 - p - (1 - al) * 40, scale=sc, alpha=al)

# =====================================================================
# 6. Book button (click the link below) 22.81 - 25.35
BW, BH = 620, 116
B_BG, BP = card(BW, BH, r=58, fill=(*ROSE, 255), sh_alpha=80)
def draw_button(fr, t):
    t_in, t_out = ws[84] - 0.04, ws[95] - 0.06
    al, sc = pop_alpha(t, t_in, t_out)
    if al <= 0: return
    img = B_BG.copy(); d = ImageDraw.Draw(img); p = BP
    d.text((p + BW / 2 - 26, p + BH / 2), "Book an intro call", font=font(INTER_XB, 40), fill=(*PURE, 255), anchor="mm")
    ax = p + BW - 70; ay = p + BH / 2
    d.ellipse([ax - 30, ay - 30, ax + 30, ay + 30], fill=(*PURE, 255))
    d.line([(ax, ay - 14), (ax, ay + 13)], fill=(*ROSE, 255), width=5)
    d.line([(ax - 11, ay + 3), (ax, ay + 14), (ax + 11, ay + 3)], fill=(*ROSE, 255), width=5, joint="curve")
    # press at "click"
    press = 1 - 0.05 * math.sin(math.pi * prog(t, ws[84] + 0.2, 0.18))
    bob = 6 * math.sin((t - t_in) * 6)
    place(fr, img, (96 + 860) / 2 - (BW + 2 * BP) / 2, 1180 - p + bob, scale=sc * press, alpha=al)

# =====================================================================
# 7. End card: area availability (25.37 - end)
T_END = ws[95] - 0.05
END_LINES = [[(95, "See"), (96, "if"), (98, "your"), (99, "area")], [(100, "is"), (101, "still*"), (102, "available?*")]]
def map_layer():
    img = Image.new("RGBA", (WD, 640), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    rng = np.random.default_rng(4)
    # soft abstract street grid
    for i in range(-2, 14):
        x = 60 + i * 90 + rng.integers(-15, 15)
        d.line([(x, 0), (x + rng.integers(-60, 60), 640)], fill=(*NUDE, 150), width=int(rng.choice([3, 3, 6])))
    for j in range(0, 9):
        y = 30 + j * 78 + rng.integers(-10, 10)
        d.line([(0, y), (WD, y + rng.integers(-40, 40))], fill=(*NUDE, 150), width=int(rng.choice([3, 3, 6])))
    d.ellipse([WD / 2 - 250, 320 - 170, WD / 2 + 250, 320 + 170], outline=(*ROSE, 90), width=3)
    m = Image.new("L", img.size, 0); md = ImageDraw.Draw(m)
    md.ellipse([90, -40, WD - 90, 680], fill=255); m = m.filter(ImageFilter.GaussianBlur(70))
    img.putalpha(Image.fromarray((np.array(img.getchannel("A"), np.float32) * np.array(m, np.float32) / 255).astype(np.uint8)))
    return img
MAP = map_layer()
def pin(d, cx, cy, s, col):
    d.ellipse([cx - s, cy - 2.6 * s, cx + s, cy - 0.6 * s], fill=col)
    d.polygon([(cx - s * 0.86, cy - 1.15 * s), (cx + s * 0.86, cy - 1.15 * s), (cx, cy)], fill=col)
    d.ellipse([cx - 0.42 * s, cy - 2.02 * s, cx + 0.42 * s, cy - 1.18 * s], fill=(*PURE, 255))
def draw_end(fr, t):
    if t < T_END: return
    k = ease_out(prog(t, T_END, 0.2))
    scene = BG.copy(); d = ImageDraw.Draw(scene)
    headline(scene, END_LINES, t, 420, size=74, lh=100)
    mk = ease_out(prog(t, T_END + 0.1, 0.4))
    m2 = MAP.copy()
    if mk < 1: m2.putalpha(m2.getchannel("A").point(lambda v: int(v * mk)))
    scene.alpha_composite(m2, dest=(0, 560))
    # pin + pulse
    cx, cy = WD / 2, 920
    for ph in (0, 0.5):
        r = ((t * 0.9 + ph) % 1)
        d.ellipse([cx - 40 - 150 * r, cy - 14 - 50 * r, cx + 40 + 150 * r, cy + 14 + 50 * r], outline=(*ROSE, int(170 * (1 - r))), width=4)
    d.ellipse([cx - 34, cy - 11, cx + 34, cy + 11], fill=(*COCOA, 40))
    pk = ease_back(prog(t, ws[99] - 0.05, 0.3), 1.8)
    if pk > 0:
        pl = Image.new("RGBA", (200, 260), (0, 0, 0, 0)); pin(ImageDraw.Draw(pl), 100, 240, 52 * pk, (*ROSE, 255))
        scene.alpha_composite(pl, dest=(int(cx - 100), int(cy - 240 - (1 - min(pk, 1)) * 40)))
    # programme block
    pa = ease_out(prog(t, ws[103] - 0.05, 0.25))
    if pa > 0:
        d.text((WD / 2, 1180), "FOR OUR", font=font(INTER_SB, 28), fill=(*MUTED, int(255 * pa)), anchor="ms")
    for i, (wi, txt) in enumerate([(105, "Med Spa Growth"), (108, "Partner Program")]):
        q = ease_out(prog(t, ws[wi] - 0.05, 0.22))
        if q > 0: d.text((WD / 2, 1268 + i * 84 + (1 - q) * 16), txt, font=font(SERIF, 80), fill=(*COCOA, int(255 * q)), anchor="ms")
    # link below pill
    lq = ease_out(prog(t, ws[109] + 0.15, 0.25))
    if lq > 0:
        bob = 7 * math.sin(t * 6)
        pw, ph_ = 360, 88; px = (WD - pw) / 2; py = 1420 + bob
        d.rounded_rectangle([px, py, px + pw, py + ph_], 44, fill=(*ROSE, int(255 * lq)))
        d.text((px + pw / 2 - 22, py + ph_ / 2), "Link below", font=font(INTER_XB, 34), fill=(*PURE, int(255 * lq)), anchor="mm")
        ax, ay = px + pw - 52, py + ph_ / 2
        d.line([(ax, ay - 13), (ax, ay + 12)], fill=(*PURE, int(255 * lq)), width=5)
        d.line([(ax - 10, ay + 2), (ax, ay + 13), (ax + 10, ay + 2)], fill=(*PURE, int(255 * lq)), width=5)
    yoff = int((1 - k) * HT * 0.35)
    if k < 1: scene.putalpha(scene.getchannel("A").point(lambda v: int(v * k)))
    _safe_comp(fr, scene, 0, yoff)

# =====================================================================
# 8. Flashes at section cuts
CH = [{"take": c["src"], "t0": c["t0"]} for c in TIMELINE]
CUT_S2 = next(c["t0"] for c in CH if c["take"] == "S2")
CUT_S4 = next(c["t0"] for c in CH if c["take"] == "S4")
FLASHES = [(CUT_S2, PURE, 0.85), (CUT_S4, BLUSH, 0.8)]
def draw_flash(fr, t):
    for tc, col, peak in FLASHES:
        x = (t - tc) / (1.6 / FPS)
        if -1.2 < x < 1.6:
            al = peak * (1 - abs(x) / (1.2 if x < 0 else 1.6))
            ov = Image.new("RGBA", (WD, HT), (*col, int(255 * clamp(al))))
            fr.alpha_composite(ov)

LAYERS = [draw_counter, draw_steps, draw_notif, draw_button, draw_calendar, draw_end, draw_flash]  # no first-frame label: not requested
