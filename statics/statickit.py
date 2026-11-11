#!/usr/bin/env python3
"""statickit: render and QA static Meta ads built as HTML.

Used by the `static-ad-creator` skill. Every ad is one self-contained HTML file
(1080x1920 canvas). Text elements carry data-role attributes so the QA can measure them:

  data-role="headline"   the main headline (exactly one per ad; may wrap several spans)
  data-role="callout"    optional callout line above the headline
  data-role="sub"        subhead / support line
  data-role="bullet"     one bullet (repeat per bullet)
  data-role="proof"      proof number, review, stat
  data-role="offer"      price / offer block
  data-role="cta"        call to action (button or line)
  data-role="logo"       client logo (image or text)
  data-role="fineprint"  legally required small print only
  data-role="native"     text that imitates organic content (handwritten note, caption on a selfie)

Commands
  python3 statickit.py setup                         install fonts (repo fonts + statics fonts)
  python3 statickit.py check  JOB/plan.json          diversity + copy-length check of the batch plan
  python3 statickit.py render JOB [--only ad03 ...]  HTML -> PNG (JOB/ads/*.html -> JOB/out/*.png)
  python3 statickit.py qa     JOB [--only ...]       measure renders, write JOB/work/qa/pass_N/ (never overwrites)
  python3 statickit.py mockup JOB [--only ...]       Facebook/Instagram feed + Story previews in JOB/out/mockups/

Canvas and zones (1080x1920, 9:16). The 4:5 feed crop is y 285-1635: everything that matters lives there.
"""
import argparse, glob, json, os, re, shutil, subprocess, sys
from pathlib import Path

W, H = 1080, 1920
FEED = (0, 285, 1080, 1635)          # 4:5 crop shown in feed placements
SAFE_X = (64, 1016)                   # side margins
STORY_TOP, STORY_BOTTOM = 250, 1560   # Stories/Reels UI covers above/below this for key text
MIN_FONT = {"fineprint": 22, "logo": 0, "_default": 34}
HEADLINE_MIN_SHARE = 0.30             # SOP: headline >= 30% of the visible (4:5) image
HERE = Path(__file__).resolve().parent
REPO = HERE.parent

# ---------------------------------------------------------------- setup
def cmd_setup(_):
    dest = Path.home() / ".fonts"; dest.mkdir(exist_ok=True)
    n = 0
    for d in (REPO / "fonts", HERE / "fonts"):
        for f in list(d.glob("*.ttf")) + list(d.glob("*.otf")):
            shutil.copy(f, dest / f.name); n += 1
    subprocess.run(["fc-cache", "-f"], check=False)
    print(f"installed {n} font files to {dest}")
    try:
        import playwright  # noqa
    except ImportError:
        print("WARNING: python playwright missing: pip install --break-system-packages playwright")
    try:
        import spellchecker  # noqa
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "--break-system-packages", "-q", "pyspellchecker"])

# ---------------------------------------------------------------- check (plan)
def words(s):
    return set(re.findall(r"[a-z0-9$%]+", s.lower())) - {"the", "a", "to", "your", "you", "and", "of", "for", "in", "is", "with", "it", "on", "we"}

def cmd_check(a):
    plan = json.load(open(a.plan))
    ads = plan["ads"]
    errs, warns = [], []
    seen = {}
    for ad in ads:
        aid = ad["id"]
        for k in ("angle", "motivator", "ad_type", "format", "image", "lines"):
            if not ad.get(k):
                errs.append(f"{aid}: missing '{k}'")
        lines = ad.get("lines", [])
        head = next((l["text"] for l in lines if l.get("role") == "headline"), "")
        if not head:
            errs.append(f"{aid}: no headline line")
        hw = len(head.split())
        if hw > 12:
            warns.append(f"{aid}: headline is {hw} words; cut toward 4-10")
        total = sum(len(l["text"].split()) for l in lines if l.get("role") != "fineprint")
        if total > 32:
            warns.append(f"{aid}: {total} words on the image; less text = better (aim <= 25)")
        for key in ("angle", "format"):
            v = (ad.get(key) or "").strip().lower()
            seen.setdefault(key, {}).setdefault(v, []).append(aid)
        ad["_w"] = words(" ".join(l["text"] for l in lines if l.get("role") in ("headline", "sub", "callout")))
    for v, ids in seen.get("angle", {}).items():
        if len(ids) > 1 and plan.get("mode") != "visual_variants":
            errs.append(f"same angle '{v}' used by {', '.join(ids)}: every ad needs its own reason to care")
    maxf = plan.get("max_per_format", 2)
    for v, ids in seen.get("format", {}).items():
        if len(ids) > maxf:
            errs.append(f"format '{v}' used {len(ids)}x ({', '.join(ids)}); max {maxf} per batch")
    mot = {}
    for ad in ads:
        mot.setdefault((ad.get("motivator") or "").lower(), []).append(ad["id"])
    if len(ads) >= 6 and len(mot) < 4:
        warns.append(f"only {len(mot)} motivator types across {len(ads)} ads; spread across pain, desire, circumstance, proof, offer, curiosity")
    for i in range(len(ads)):
        for j in range(i + 1, len(ads)):
            A, B = ads[i]["_w"], ads[j]["_w"]
            if A and B:
                jac = len(A & B) / len(A | B)
                if jac >= 0.45:
                    warns.append(f"{ads[i]['id']} and {ads[j]['id']} share {jac:.0%} of their headline words; Meta may treat them as one ad")
    for e in errs: print("ERROR  ", e)
    for w in warns: print("WARNING", w)
    print(f"{len(ads)} ads, {len(errs)} errors, {len(warns)} warnings")
    sys.exit(1 if errs else 0)

# ---------------------------------------------------------------- render
MEASURE_JS = r"""
() => {
  const out = [];
  document.querySelectorAll('[data-role]').forEach((el, i) => {
    const role = el.getAttribute('data-role');
    const r = document.createRange(); r.selectNodeContents(el);
    let rects = Array.from(r.getClientRects()).filter(q => q.width > 1 && q.height > 1);
    if (!rects.length) { const b = el.getBoundingClientRect(); rects = [b]; }
    let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;
    rects.forEach(q => {x0=Math.min(x0,q.left);y0=Math.min(y0,q.top);x1=Math.max(x1,q.right);y1=Math.max(y1,q.bottom);});
    // smallest font size of any text node inside
    let minFont = 1e9, best = null, bestLen = -1;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let n; while ((n = walker.nextNode())) {
      if (!n.textContent.trim()) continue;
      const cs = getComputedStyle(n.parentElement);
      minFont = Math.min(minFont, parseFloat(cs.fontSize));
      const L = n.textContent.trim().length;
      if (L > bestLen) { bestLen = L; best = cs.color; }
    }
    const overflow = el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 2;
    out.push({i, role, text: el.innerText.trim(), box: [x0,y0,x1,y1],
              minFont: minFont === 1e9 ? null : minFont, color: best,
              overflow: overflow && getComputedStyle(el).overflow !== 'visible' ? true : false,
              tag: el.tagName.toLowerCase()});
  });
  const imgs = Array.from(document.images).map(im => ({src: im.getAttribute('src'), ok: im.complete && im.naturalWidth > 0}));
  const fonts = Array.from(document.fonts).map(f => [f.family, f.status]);
  return {elements: out, images: imgs, fonts, scrollH: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth};
}
"""
HIDE_TEXT_CSS = "[data-role], [data-role] * { color: transparent !important; -webkit-text-stroke: 0 !important; text-shadow: none !important; } [data-role] img, img[data-role] { opacity: 0 !important; }"

def ad_files(job, only):
    files = sorted(glob.glob(str(Path(job) / "ads" / "*.html")))
    if only:
        files = [f for f in files if Path(f).stem in only]
    return files

def cmd_render(a):
    from playwright.sync_api import sync_playwright
    job = Path(a.job); (job / "out").mkdir(exist_ok=True); (job / "work" / "measure").mkdir(parents=True, exist_ok=True)
    files = ad_files(job, a.only)
    if not files:
        sys.exit("no ads/*.html found")
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        for f in files:
            stem = Path(f).stem
            pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            pg.goto(Path(f).resolve().as_uri())
            pg.wait_for_load_state("networkidle")
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(150)
            out = job / "out" / f"{stem}.png"
            pg.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": W, "height": H})
            m = pg.evaluate(MEASURE_JS)
            pg.add_style_tag(content=HIDE_TEXT_CSS)
            pg.wait_for_timeout(50)
            pg.screenshot(path=str(job / "work" / "measure" / f"{stem}_bg.png"), clip={"x": 0, "y": 0, "width": W, "height": H})
            json.dump(m, open(job / "work" / "measure" / f"{stem}.json", "w"), indent=1)
            pg.close()
            bad = [i["src"] for i in m["images"] if not i["ok"]]
            print(f"rendered {out}" + (f"  BROKEN IMAGES: {bad}" if bad else ""))
        b.close()

# ---------------------------------------------------------------- qa
def lum(rgb):
    def c(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * c(r) + 0.7152 * c(g) + 0.0722 * c(b)

def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def parse_rgb(s):
    nums = [float(x) for x in re.findall(r"[\d.]+", s or "")]
    return tuple(int(v) for v in nums[:3]) if len(nums) >= 3 else None

def next_pass(job):
    q = Path(job) / "work" / "qa"; q.mkdir(parents=True, exist_ok=True)
    n = 1
    while (q / f"pass_{n}").exists():
        n += 1
    d = q / f"pass_{n}"; d.mkdir(); return d

def font(size, bold=False):
    from PIL import ImageFont
    for name in (["Inter-Bold.ttf"] if bold else ["Inter-Regular.ttf", "Inter-Medium.ttf"]):
        for d in (REPO / "fonts", Path.home() / ".fonts"):
            if (d / name).exists():
                return ImageFont.truetype(str(d / name), size)
    return ImageFont.load_default()

def cmd_qa(a):
    from PIL import Image, ImageDraw, ImageStat
    import numpy as np
    job = Path(a.job)
    files = ad_files(job, a.only)
    d = next_pass(job)
    report = ["# QA report", "", f"Pass: {d.name}", ""]
    all_text = []
    thumbs = []
    summary = []
    try:
        from spellchecker import SpellChecker
        sp = SpellChecker()
        extra = Path(job) / "work" / "dictionary.txt"   # client names, treatments, brand words
        if extra.exists():
            sp.word_frequency.load_words([w.strip().lower() for w in extra.read_text().split() if w.strip()])
    except Exception:
        sp = None
    for f in files:
        stem = Path(f).stem
        png = job / "out" / f"{stem}.png"
        mj = job / "work" / "measure" / f"{stem}.json"
        if not png.exists() or not mj.exists():
            report.append(f"## {stem}\nNOT RENDERED: run render first\n"); continue
        m = json.load(open(mj))
        img = Image.open(png).convert("RGB")
        bg = Image.open(job / "work" / "measure" / f"{stem}_bg.png").convert("RGB")
        errs, warns, notes = [], [], []
        els = m["elements"]
        heads = [e for e in els if e["role"] == "headline"]
        if len(heads) != 1:
            errs.append(f"{len(heads)} headline elements (need exactly 1 data-role=headline)")
        feed_area = (FEED[2] - FEED[0]) * (FEED[3] - FEED[1])
        share = 0
        if heads:
            x0, y0, x1, y1 = heads[0]["box"]
            share = max(0, (x1 - x0)) * max(0, (y1 - y0)) / feed_area
            notes.append(f"headline area {share:.0%} of the 4:5 view")
            if share < HEADLINE_MIN_SHARE:
                errs.append(f"headline covers {share:.0%} of the visible image (rule: >= 30%). Make it bigger or shorter")
            # headline should be the biggest text
            hf = heads[0]["minFont"] or 0
            for e in els:
                if e["role"] not in ("headline", "offer", "proof", "native", "logo") and (e["minFont"] or 0) > hf:
                    warns.append(f"'{e['text'][:30]}' ({e['role']}) uses bigger type than the headline")
        if m.get("scrollH", H) > H + 2 or m.get("scrollW", W) > W + 2:
            errs.append(f"page is {m.get('scrollW')}x{m.get('scrollH')}: content spills past the 1080x1920 canvas")
        for e in els:
            x0, y0, x1, y1 = e["box"]
            label = f"{e['role']} '{e['text'][:28]}'"
            if e["role"] != "logo" and e["text"]:
                all_text.append((stem, e["role"], e["text"]))
            key = e["role"] in ("headline", "callout", "sub", "bullet", "proof", "offer", "cta", "native")
            if key and (y0 < FEED[1] or y1 > FEED[3]):
                errs.append(f"{label} is outside the 4:5 feed crop (y {int(y0)}-{int(y1)}; keep within 285-1635)")
            if key and (x0 < SAFE_X[0] - 1 or x1 > SAFE_X[1] + 1):
                warns.append(f"{label} is within 64px of the side edge")
            if key and y1 > STORY_BOTTOM and e["role"] in ("headline", "cta", "offer"):
                warns.append(f"{label} ends at y {int(y1)}: Stories/Reels UI covers below ~{STORY_BOTTOM}")
            mf = e.get("minFont")
            lim = MIN_FONT.get(e["role"], MIN_FONT["_default"])
            if mf and mf < lim:
                (warns if e["role"] == "fineprint" else errs).append(f"{label} font {mf:.0f}px is too small for a phone (min {lim}px)")
            if e.get("overflow"):
                errs.append(f"{label} overflows its box (text clipped)")
            # contrast against what's actually behind the text
            col = parse_rgb(e.get("color"))
            bx = (max(0, int(x0)), max(0, int(y0)), min(W, int(x1)), min(H, int(y1)))
            if col and key and bx[2] - bx[0] > 4 and bx[3] - bx[1] > 4:
                region = bg.crop(bx)
                st = ImageStat.Stat(region)
                med = tuple(int(v) for v in st.median)
                spread = float(np.asarray(region, dtype=float).std(axis=(0, 1)).mean())
                cr = contrast(col, med)
                need = 3.0 if e["role"] in ("headline", "offer", "proof") else 4.5
                if cr < need:
                    (errs if cr < need * 0.75 else warns).append(f"{label} contrast {cr:.1f}:1 against its background (need {need}:1)")
                if spread > 48 and e["role"] not in ("native",):
                    warns.append(f"{label} sits on a busy background (texture {spread:.0f}); add a scrim, panel or shadow")
            if sp and e["text"] and e["role"] != "logo":
                toks = [t for t in re.findall(r"[A-Za-z][A-Za-z'’]+", e["text"]) if len(t) > 2]
                unk = sp.unknown([t.lower().replace("’", "'") for t in toks])
                if unk:
                    warns.append(f"spellcheck: check {sorted(unk)} in {e['role']}")
        nblocks = len([e for e in els if e["role"] not in ("logo", "fineprint")])
        if nblocks > 7:
            warns.append(f"{nblocks} text blocks: less text = better, cut something")
        for i in m["images"]:
            if not i["ok"]:
                errs.append(f"broken image {i['src']}")
        # overlay
        ov = img.copy(); dr = ImageDraw.Draw(ov, "RGBA")
        dr.rectangle([0, 0, W, FEED[1]], fill=(255, 0, 0, 70)); dr.rectangle([0, FEED[3], W, H], fill=(255, 0, 0, 70))
        dr.line([0, STORY_BOTTOM, W, STORY_BOTTOM], fill=(255, 140, 0, 200), width=3)
        dr.line([SAFE_X[0], 0, SAFE_X[0], H], fill=(255, 0, 0, 120), width=2); dr.line([SAFE_X[1], 0, SAFE_X[1], H], fill=(255, 0, 0, 120), width=2)
        colors = {"headline": (0, 200, 255, 255), "cta": (0, 255, 120, 255), "offer": (255, 220, 0, 255), "proof": (255, 220, 0, 255)}
        for e in els:
            x0, y0, x1, y1 = e["box"]
            dr.rectangle([x0, y0, x1, y1], outline=colors.get(e["role"], (255, 0, 255, 255)), width=4)
            dr.text((x0 + 4, max(0, y0 - 26)), e["role"], fill=(255, 255, 255, 255), font=font(22, True))
        ov.save(d / f"{stem}_zones.jpg", quality=85)
        img.crop(FEED).save(d / f"{stem}_4x5.jpg", quality=88)
        thumbs.append((stem, img))
        status = "FAIL" if errs else ("CHECK" if warns else "PASS")
        summary.append((stem, status, share))
        report += [f"## {stem}: {status}", *[f"- {n}" for n in notes], *[f"- ERROR: {e}" for e in errs], *[f"- WARNING: {w}" for w in warns], ""]
    # visual similarity between ads (layout sameness)
    if len(thumbs) > 1:
        vecs = {}
        for stem, im in thumbs:
            g = np.asarray(im.crop(FEED).convert("L").resize((24, 30)), dtype=float).ravel()
            g = (g - g.mean()) / (g.std() + 1e-6); vecs[stem] = g
        sims = []
        keys = list(vecs)
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                c = float(np.dot(vecs[keys[i]], vecs[keys[j]]) / len(vecs[keys[i]]))
                if c > 0.80:
                    sims.append(f"- {keys[i]} and {keys[j]} look alike (layout similarity {c:.2f}); change composition, imagery or colour blocking")
        report += ["## Batch: visual sameness", *(sims or ["- no near-identical layouts found"]), ""]
    # contact sheet (phone-size thumbnails: judge legibility here)
    if thumbs:
        tw, th = 300, 533; cols = min(5, len(thumbs)); rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (tw + 20) + 20, rows * (th + 60) + 20), (24, 24, 27))
        sd = ImageDraw.Draw(sheet)
        for k, (stem, im) in enumerate(thumbs):
            x = 20 + (k % cols) * (tw + 20); y = 20 + (k // cols) * (th + 60)
            sheet.paste(im.resize((tw, th)), (x, y + 30))
            st = next(s for s in summary if s[0] == stem)
            sd.text((x, y + 2), f"{stem}  {st[1]}", fill=(255, 255, 255), font=font(20, True))
        sheet.save(d / "sheet.jpg", quality=85)
    with open(d / "texts.md", "w") as t:
        t.write("# Every on-image string (proofread all of it)\n\n")
        for stem, role, txt in all_text:
            t.write(f"- {stem} [{role}]: {txt}\n")
    report.insert(4, "| ad | status | headline share |\n|---|---|---|\n" + "\n".join(f"| {s} | {st} | {sh:.0%} |" for s, st, sh in summary) + "\n")
    (d / "report.md").write_text("\n".join(report))
    print(f"wrote {d}/report.md, sheet.jpg, *_zones.jpg, *_4x5.jpg, texts.md")
    for s, st, sh in summary:
        print(f"  {s}: {st} (headline {sh:.0%})")

# ---------------------------------------------------------------- mockups
def cmd_mockup(a):
    from PIL import Image, ImageDraw
    job = Path(a.job); od = job / "out" / "mockups"; od.mkdir(parents=True, exist_ok=True)
    name = a.page or "Brand"
    for f in ad_files(job, a.only):
        stem = Path(f).stem; png = job / "out" / f"{stem}.png"
        if not png.exists():
            continue
        ad = Image.open(png).convert("RGB")
        # Instagram feed: 4:5 crop in a feed frame
        fw = 1080; img45 = ad.crop(FEED)
        feed = Image.new("RGB", (fw, 140 + 1350 + 260), (255, 255, 255)); dr = ImageDraw.Draw(feed)
        dr.ellipse([30, 34, 102, 106], fill=(220, 220, 225)); dr.text((122, 38), name.lower().replace(" ", ""), fill=(10, 10, 10), font=font(32, True))
        dr.text((122, 78), "Sponsored", fill=(110, 110, 115), font=font(26))
        feed.paste(img45, (0, 140))
        dr.rectangle([0, 1490, fw, 1580], fill=(245, 245, 247)); dr.text((30, 1515), "Learn more", fill=(10, 10, 10), font=font(32, True)); dr.text((fw - 60, 1508), ">", fill=(10, 10, 10), font=font(40, True))
        for k, x in enumerate((30, 110, 190)):
            dr.ellipse([x, 1610, x + 52, 1662], outline=(20, 20, 20), width=4)
        dr.text((30, 1690), (a.primary or "Primary text appears here...")[:60], fill=(30, 30, 30), font=font(28))
        feed.save(od / f"{stem}_feed.jpg", quality=88)
        # Story / Reels: full 9:16 with UI overlays
        st = ad.copy(); sd = ImageDraw.Draw(st, "RGBA")
        sd.rectangle([0, 0, W, 230], fill=(0, 0, 0, 60)); sd.rectangle([24, 30, W - 24, 36], fill=(255, 255, 255, 200))
        sd.ellipse([30, 70, 100, 140], fill=(230, 230, 230, 255)); sd.text((116, 76), name, fill=(255, 255, 255, 255), font=font(30, True)); sd.text((116, 112), "Sponsored", fill=(255, 255, 255, 220), font=font(24))
        sd.rectangle([0, 1640, W, H], fill=(0, 0, 0, 90))
        sd.rounded_rectangle([340, 1700, 740, 1790], radius=45, fill=(255, 255, 255, 235)); sd.text((440, 1722), "Learn more", fill=(0, 0, 0, 255), font=font(34, True))
        st.save(od / f"{stem}_story.jpg", quality=88)
        print(f"mockups for {stem}")

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    c = sub.add_parser("check"); c.add_argument("plan")
    for n in ("render", "qa", "mockup"):
        s = sub.add_parser(n); s.add_argument("job"); s.add_argument("--only", nargs="*")
        if n == "mockup":
            s.add_argument("--page", help="client page name shown in the mockup"); s.add_argument("--primary", help="primary text snippet")
    a = ap.parse_args()
    {"setup": cmd_setup, "check": cmd_check, "render": cmd_render, "qa": cmd_qa, "mockup": cmd_mockup}[a.cmd](a)

if __name__ == "__main__":
    main()
