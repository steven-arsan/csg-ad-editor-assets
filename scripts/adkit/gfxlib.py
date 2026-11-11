"""Drawing helpers for code-built graphics (cards, counters, kinetic headlines, pops).

Used by compose.py and by job-specific layer files (plan layer {"type": "python"}).
All drawing is on 1080x1920 RGBA PIL frames.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WD, HT = 1080, 1920
_FONT_DIRS = [os.path.expanduser("~/.fonts"),
              os.path.join(os.environ.get("ADKIT_ASSETS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "fonts")]
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
_fc = {}

# common font files (see fonts/INDEX.md)
INTER_XB, INTER_B, INTER_SB, INTER_M = "Inter-ExtraBold.ttf", "Inter-Bold.ttf", "Inter-SemiBold.ttf", "Inter-Medium.ttf"
SERIF, SERIF_I, NIMBUS = "DMSerifDisplay-Regular.ttf", "DMSerifDisplay-Italic.ttf", "NimbusSans-Regular.otf"


def font(name, size):
    """Load a font by file name (from ~/.fonts or assets/fonts). name='emoji' -> Noto Color Emoji (use size 109)."""
    k = (name, size)
    if k not in _fc:
        if name == "emoji":
            path = EMOJI_FONT
        else:
            path = next((os.path.join(d, name) for d in _FONT_DIRS if os.path.exists(os.path.join(d, name))), name)
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


def emoji(ch, px):
    """A colour emoji as an RGBA image px tall (libass can't draw colour emoji; overlay this instead)."""
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=font("emoji", 109), embedded_color=True)
    im = im.crop(im.getbbox())
    return im.resize((max(1, int(im.width * px / im.height)), px), Image.LANCZOS)


def rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def a(c, al):
    return (*c, int(al))


# ---------- easing ----------
def clamp(x, lo=0.0, hi=1.0): return max(lo, min(hi, x))
def ease_out(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_in(x): x = clamp(x); return x ** 3
def ease_in_out(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def ease_back(x, s=1.4):
    x = clamp(x); x -= 1; return x * x * ((s + 1) * x + s) + 1
def prog(t, t0, dur): return clamp((t - t0) / dur) if dur > 0 else float(t >= t0)


def pop_alpha(t, t_in, t_out, fin=0.17, fout=0.15):
    """(alpha, scale) for an element that pops in at t_in and out at t_out."""
    if t < t_in or t > t_out:
        return 0, 1
    pi = prog(t, t_in, fin); po = prog(t, t_out - fout, fout)
    return ease_out(pi) * (1 - ease_in(po)), 0.9 + 0.1 * ease_back(pi, 1.2) - 0.04 * po


# ---------- shapes ----------
def card(w, h, r=34, fill=(255, 255, 255), border=None, shadow=True, shadow_col=(59, 47, 43), sh_alpha=60, sh_blur=22, sh_dy=14):
    """Rounded card with a soft shadow. Returns (img, pad): the card's top-left sits at (pad, pad)."""
    pad = 60 if shadow else 0
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        m = Image.new("L", img.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([pad, pad + sh_dy, pad + w, pad + h + sh_dy], r, fill=sh_alpha)
        sh = Image.new("RGBA", img.size, (*shadow_col, 0)); sh.putalpha(m.filter(ImageFilter.GaussianBlur(sh_blur)))
        img = Image.alpha_composite(img, sh)
    ImageDraw.Draw(img).rounded_rectangle([pad, pad, pad + w, pad + h], r, fill=fill, outline=border, width=2 if border else 0)
    return img, pad


def rounded(img, r):
    m = Image.new("L", (img.width * 3, img.height * 3), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, m.width - 1, m.height - 1], r * 3, fill=255)
    out = img.convert("RGBA"); out.putalpha(m.resize(img.size, Image.LANCZOS)); return out


def gradient_bg(top=(250, 246, 241), bottom=(241, 216, 209), glow=(255, 255, 255)):
    g = np.zeros((HT, WD, 3), np.float32)
    yy = np.linspace(0, 1, HT)[:, None]
    for j in range(3):
        g[:, :, j] = top[j] * (1 - yy) + bottom[j] * yy
    xx, yv = np.meshgrid(np.linspace(-1, 1, WD), np.linspace(-1, 1, HT))
    gl = np.exp(-((xx + 0.3) ** 2 + (yv + 0.45) ** 2) / 0.35)[:, :, None]
    g = g * (1 - 0.25 * gl) + np.array(glow, np.float32) * 0.25 * gl
    return Image.fromarray(g.clip(0, 255).astype(np.uint8)).convert("RGBA")


def check_mark(d, cx, cy, s, col, width=5):
    d.line([(cx - s * 0.45, cy + s * 0.02), (cx - s * 0.12, cy + s * 0.32), (cx + s * 0.48, cy - s * 0.3)], fill=col, width=width, joint="curve")


def text_w(txt, f): return f.getlength(txt)


# ---------- compositing ----------
def _safe_comp(frame, im, x, y):
    l, t = max(0, -x), max(0, -y)
    r, b = min(im.width, frame.width - x), min(im.height, frame.height - y)
    if r > l and b > t:
        frame.alpha_composite(im.crop((l, t, r, b)), dest=(x + l, y + t))


def place(frame, img, x, y, scale=1.0, alpha=1.0, anchor="tl"):
    """Composite img onto frame. (x, y) = top-left (anchor 'tl') or centre (anchor 'c') of the unscaled image."""
    if alpha <= 0.003:
        return
    w, h = img.size
    if abs(scale - 1) > 0.002:
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        im = img.resize((nw, nh), Image.BICUBIC)
        x, y = (x - nw / 2, y - nh / 2) if anchor == "c" else (x + (w - nw) / 2, y + (h - nh) / 2)
    else:
        im = img
        if anchor == "c":
            x, y = x - w / 2, y - h / 2
    if alpha < 0.997:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    _safe_comp(frame, im, int(round(x)), int(round(y)))


def fade(img, alpha):
    if alpha >= 0.997:
        return img
    im = img.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha))); return im


# ---------- text ----------
def headline(img, lines, t, ws, y0, size=66, lh=86, x0=None, col=(59, 47, 43), accent=(185, 138, 124),
             font_main=INTER_XB, font_accent=SERIF_I):
    """Kinetic headline: words appear on their spoken word.
    lines = [[(word_index, "Only"), (52, "the"), (53, "qualified*")], ...]; a trailing * = accent font/colour."""
    d = ImageDraw.Draw(img)
    fs, fa = font(font_main, size), font(font_accent, int(size * 1.2))
    for li, words in enumerate(lines):
        parts = [(w.rstrip("*"), w.endswith("*"), wi) for wi, w in words]
        widths = [text_w(w, fa if acc else fs) for w, acc, _ in parts]
        tot = sum(widths) + 18 * (len(parts) - 1)
        x = (WD - tot) / 2 if x0 is None else x0
        y = y0 + li * lh
        for (w, acc, wi), ww in zip(parts, widths):
            k = ease_out(prog(t, ws[wi] - 0.04, 0.16))
            if k > 0:
                d.text((x, y + (1 - k) * 18), w, font=fa if acc else fs, fill=(*(accent if acc else col), int(255 * k)), anchor="ls")
            x += ww + 18


def counter_text(t, t0, dur, v0, v1, fmt="${:,.0f}"):
    """Number counting from v0 to v1 between t0 and t0+dur (ease-out)."""
    return fmt.format(v0 + (v1 - v0) * ease_out(prog(t, t0, dur)))


def bob(t, amp=6, speed=3.0):
    return amp * math.sin(t * speed)
