#!/usr/bin/env python3
"""HerDay — one command in, one 9:16 reel out.

Usage:
    python make.py                      # renders episode 1 from episodes/ep01.txt
    python make.py episodes/ep02.txt    # any script file
    python make.py --preview            # no TTS (timing estimated, silent voice) for quick visual checks

Script format: one line per beat ->  SPEAKER: text   (SPEAKER = CRAMPY or DIDI)
Output: output/<episode>.mp4  (1080x1920, 30fps, voice + soft synth music)
"""
import asyncio, math, os, random, subprocess, sys, tempfile, json, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
EPLABEL = "EP 01"
ROOT = Path(__file__).parent
OUT = ROOT / "output"
MAROON, PEACH, RED, WHITE = (90, 15, 31), (255, 217, 199), (230, 57, 70), (255, 255, 255)
VOICES = {  # free Microsoft neural voices via edge-tts
    "DIDI":   dict(voice="en-IN-NeerjaNeural",  rate="-5%",  pitch="+0Hz"),
    "CRAMPY": dict(voice="en-IN-PrabhatNeural", rate="+10%", pitch="-15Hz"),
}
COLOR = {"DIDI": PEACH, "CRAMPY": RED}
DISCLAIMER = "Not medical advice. Severe pain? See a doctor."
BANNED = re.compile(r"\b\d+\s?(mg|ml|tablets?|pills?)\b", re.I)  # safety: no doses ever

def font(size):
    for f in [str(ROOT / "assets/fonts/Poppins-Bold.ttf"), "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Black.ttf",
              "C:/Windows/Fonts/ariblk.ttf", "/Library/Fonts/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)

def sh(*a):
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def duration(path):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path],
                       capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])

# ---------- 1. script ----------
def load_script(path):
    beats = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if ":" not in line: continue
        sec = "STORY"
        m0 = re.match(r"^(.*?)\|\s*([A-Za-z]+)\s*:(.*)$", line)
        if m0:
            sec, who, text = m0.group(1).strip(), m0.group(2), m0.group(3)
        else:
            who, text = line.split(":", 1)
        who = who.strip().upper()
        if who not in VOICES: continue
        if BANNED.search(text):
            sys.exit(f"SAFETY CHECK FAILED — dosage in script: {text!r}")
        scene_key, arg = None, ""
        m = re.search(r"\[([^\]]+)\]", sec)
        if m:
            scene_key, _, arg = m.group(1).partition(":"); sec = sec[:m.start()].strip()
        sec = sec.upper()
        scene_key = scene_key or {"HOOK": "hook", "THE PROBLEM": "crowd", "WHY IT HURTS": "pgsq", "WHAT HELPS": "helps",
                                  "RED FLAG": "redflag", "MEET HERDAY": "brand"}.get(sec, "phone")
        beats.append({"who": who, "text": text.strip(), "sec": sec, "scene": scene_key, "arg": arg.strip()})
    if not beats: sys.exit("empty script")
    return beats

# ---------- 2. voice ----------
async def tts(beats, tmp, preview):
    for i, b in enumerate(beats):
        p = f"{tmp}/v{i}.mp3"
        if preview:  # silent placeholder, ~2.6 words/sec
            d = max(1.2, len(b["text"].split()) / 2.6)
            sh("ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", f"{d}", p)
        else:
            import edge_tts
            for attempt in range(4):  # retry network blips
                try:
                    await edge_tts.Communicate(b["text"], **VOICES[b["who"]]).save(p)
                    break
                except Exception as e:
                    if attempt == 3:
                        sys.exit(f"Voice generation failed after 4 tries: {e}")
                    await asyncio.sleep(5 * (attempt + 1))
        b["audio"], b["dur"] = p, duration(p)

# ---------- 3. visuals ----------
def gradient():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(90 - 60 * t), int(15 - 8 * t), int(31 - 12 * t)))
    return img

def crampy(size, t, angry):
    """Spiky red blob villain, procedurally drawn."""
    s = size
    im = Image.new("RGBA", (s * 2, s * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = s
    pts, n = [], 28
    for k in range(n):
        a = 2 * math.pi * k / n
        r = s * (0.78 if k % 2 else 0.98) + (math.sin(t * 9 + k) * s * 0.04 if angry else 0)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=RED)
    d.ellipse([cx - s * .7, cy - s * .7, cx + s * .7, cy + s * .7], fill=(214, 40, 57))
    for ex in (-1, 1):  # eyes + angry brows
        x = cx + ex * s * .28
        d.ellipse([x - s * .14, cy - s * .2, x + s * .14, cy + s * .08], fill=WHITE)
        px = x + (math.sin(t * 2) * s * .04)
        d.ellipse([px - s * .06, cy - s * .1, px + s * .06, cy + s * .02], fill=(20, 0, 5))
        d.line([(x - ex * s * .2, cy - s * .32), (x + ex * s * .18, cy - s * .2)], fill=(60, 0, 10), width=max(6, s // 14))
    mo = s * (.12 + (.08 * abs(math.sin(t * 14)) if angry else 0))  # grin / talking mouth
    d.chord([cx - s * .3, cy + s * .1, cx + s * .3, cy + s * .1 + mo * 2], 0, 180, fill=(40, 0, 8))
    return im

def outlined(d, xy, text, f, fill, stroke=10):
    d.text(xy, text, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=(15, 0, 4))

def chunks(words, n=3):
    return [words[i:i + n] for i in range(0, len(words), n)]


def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3

def uma(scale, squeeze, mood, t):
    """Uma the uterus: peach body, fallopian-tube arms with ovary hands, face."""
    S = int(520 * scale); im = Image.new("RGBA", (S * 2, S * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cx, cy = S, S
    sx = 1 - 0.18 * squeeze; sy = 1 + 0.08 * squeeze
    bw, bh = S * .45 * sx, S * .42 * sy
    wave = math.sin(t * 3) * S * .03
    for side in (-1, 1):  # tubes + ovaries (waving arms)
        pts = [(cx + side * bw * .8, cy - bh * .5), (cx + side * bw * 1.4, cy - bh * 1.0 + wave * side),
               (cx + side * bw * 1.9, cy - bh * .6 - wave * side)]
        d.line(pts, fill=(240, 150, 160), width=int(S * .07), joint="curve")
        ox, oy = pts[-1]
        d.ellipse([ox - S * .12, oy - S * .09, ox + S * .12, oy + S * .09], fill=(250, 170, 180))
    d.ellipse([cx - bw, cy - bh, cx + bw, cy + bh * .7], fill=(255, 190, 195))     # body
    d.polygon([(cx - bw * .45, cy + bh * .5), (cx + bw * .45, cy + bh * .5),
               (cx + bw * .2, cy + bh * 1.15), (cx - bw * .2, cy + bh * 1.15)], fill=(255, 190, 195))
    d.ellipse([cx - bw * .7, cy - bh * .6, cx - bw * .25, cy - bh * .2], fill=(255, 225, 225))  # shine
    ey = cy - bh * .05
    for ex in (-1, 1):
        x = cx + ex * bw * .35
        if mood == "pain":   # squeezed shut eyes  > <
            d.line([(x - S*.06, ey - S*.05), (x + S*.06*ex*-1 if False else x, ey), (x - S*.06, ey + S*.05)] if ex < 0 else
                   [(x + S*.06, ey - S*.05), (x, ey), (x + S*.06, ey + S*.05)], fill=(90, 15, 31), width=int(S*.025))
        else:
            d.ellipse([x - S*.05, ey - S*.06, x + S*.05, ey + S*.06], fill=(90, 15, 31))
            d.ellipse([x - S*.02, ey - S*.045, x + S*.01, ey - S*.015], fill=WHITE)
        d.ellipse([x - S*.07, ey + S*.07, x + S*.03, ey + S*.11], fill=(255, 140, 150))  # blush
    my = cy + bh * .25
    if mood == "pain":
        d.arc([cx - S*.08, my, cx + S*.08, my + S*.1], 200, 340, fill=(90, 15, 31), width=int(S*.022))
        for k in range(2):  # sweat drops
            dx = cx + bw * (0.9 + .1 * k); dy = cy - bh * .5 + ((t * 300 + k * 90) % 140)
            d.ellipse([dx - 12, dy - 16, dx + 12, dy + 16], fill=(150, 210, 255))
    else:
        d.chord([cx - S*.09, my - S*.03, cx + S*.09, my + S*.1], 0, 180, fill=(90, 15, 31))
    return im

def icon_bottle(s):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([s*.2, s*.25, s*.8, s*.95], s*.18, fill=(255, 120, 90))
    d.rectangle([s*.4, s*.08, s*.6, s*.28], fill=(200, 80, 60))
    for k in range(3): d.line([(s*.3, s*(.45+.15*k)), (s*.7, s*(.45+.15*k))], fill=(255,170,140), width=int(s*.04))
    return im

def icon_bed(s):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([s*.05, s*.55, s*.95, s*.75], 10, fill=(160, 170, 255))
    d.rounded_rectangle([s*.1, s*.42, s*.35, s*.58], 12, fill=WHITE)
    d.rectangle([s*.05, s*.4, s*.1, s*.9], fill=(120,130,220)); d.rectangle([s*.9, s*.55, s*.95, s*.9], fill=(120,130,220))
    f = font(max(4, int(s*.18))); d.text((s*.6, s*.25), "Zz", font=f, fill=WHITE, anchor="mm")
    return im

def icon_doc(s):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.ellipse([s*.05, s*.05, s*.95, s*.95], fill=WHITE)
    d.rectangle([s*.42, s*.2, s*.58, s*.8], fill=RED); d.rectangle([s*.2, s*.42, s*.8, s*.58], fill=RED)
    return im


def icon_move(s):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im); w = max(2, int(s*.07)); c = (120, 200, 140)
    d.ellipse([s*.42, s*.05, s*.58, s*.21], fill=c)
    d.line([(s*.5, s*.22), (s*.5, s*.58)], fill=c, width=w)
    d.line([(s*.15, s*.18), (s*.5, s*.32), (s*.85, s*.18)], fill=c, width=w)
    d.line([(s*.25, s*.95), (s*.5, s*.58), (s*.75, s*.95)], fill=c, width=w)
    return im

def flag(s, t):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.rectangle([s*.12, s*.05, s*.17, s*.98], fill=(230, 220, 210))
    pts = []
    for k in range(21):
        x = s*.17 + s*.7*k/20; pts.append((x, s*.08 + s*.05*math.sin(t*8 + k*.5)))
    for k in range(20, -1, -1):
        x = s*.17 + s*.7*k/20; pts.append((x, s*.5 + s*.05*math.sin(t*8 + k*.5)))
    d.polygon(pts, fill=RED)
    return im

def scene_redflag(lt, t, d, frame):
    pulse = 0.5 + 0.5 * math.sin(t * 12)
    frame.alpha_composite(Image.new("RGBA", (W, H), (255, 0, 30, int(35 * pulse))))
    d = ImageDraw.Draw(frame)
    for r in range(3):  # alarm rings
        rr = 140 + ((t * 260 + r * 120) % 360)
        d.ellipse([540 - rr, 560 - rr, 540 + rr, 560 + rr], outline=(255, 80, 90), width=6)
    f = flag(300, t); frame.alpha_composite(f, (390, 410)); d = ImageDraw.Draw(frame)
    items = ["Pain stops work or college", "Pain keeps getting worse", "Nothing seems to help"]
    for j, txt in enumerate(items):
        p = ease((lt - 0.1 - j * 0.15) * 5)
        if p <= 0: continue
        y = 790 + j * 120; x = int(140 - 600 * (1 - p))
        d.rounded_rectangle([x, y, x + 800, y + 95], 24, fill=(255, 245, 240))
        d.ellipse([x + 20, y + 20, x + 75, y + 75], fill=RED)
        d.text((x + 47, y + 47), "!", font=font(40), fill=WHITE, anchor="mm")
        d.text((x + 100, y + 47), txt, font=font(40), fill=MAROON, anchor="lm")
    if lt > 0.65:
        k = ease((lt - .65) * 6)
        d.rounded_rectangle([140, 1160, 940, 1160 + int(100 * k)], 50, fill=RED)
        if k > .8: d.text((540, 1210), "SEE A GYNAECOLOGIST", font=font(44), fill=WHITE, anchor="mm")

def scene_brand(lt, t, d, frame):
    k = ease(lt * 3)
    for r in range(14):  # sunburst
        a = r * math.pi / 7 + t * .4
        d.polygon([(540, 560), (540 + 900*math.cos(a), 560 + 900*math.sin(a)), (540 + 900*math.cos(a + .18), 560 + 900*math.sin(a + .18))], fill=(120, 25, 45))
    u = uma(0.35 + 0.35 * k, 0, "ok", t); frame.alpha_composite(u, (540 - u.width//2, 540 - u.height//2)); d = ImageDraw.Draw(frame)
    if lt > .15:
        kk = ease((lt - .15) * 5)
        outlined(d, (540, 860), "HerDay", font(int(170 * kk) + 1), PEACH, 12)
        d.text((540, 975), "LESS PAIN  ·  BETTER MOOD", font=font(40), fill=(255, 210, 80), anchor="mm")
    pillars = [("LESS PAIN", RED), ("BETTER MOOD", (255, 140, 160)), ("MORE YOU", (120, 130, 220))]
    for j, (txt, col) in enumerate(pillars):
        p = ease((lt - 0.35 - j * 0.12) * 5)
        if p <= 0: continue
        x = 110 + j * 300; y = 1060 + int(80 * (1 - p))
        d.rounded_rectangle([x, y, x + 260, y + 120], 26, fill=col)
        d.text((x + 130, y + 60), txt, font=font(31), fill=WHITE, anchor="mm")


# ---------- product art (generic shapes; swap for real packshots later) ----------
def prod_drink(s, t):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    d.polygon([(s*.25, s*.25), (s*.75, s*.25), (s*.68, s*.95), (s*.32, s*.95)], fill=(255, 255, 255, 90), outline=WHITE)
    lv = s*.42 + s*.02*math.sin(t*4)
    d.polygon([(s*.255 + (lv-s*.25)*.14, lv), (s*.745 - (lv-s*.25)*.14, lv), (s*.68, s*.94), (s*.32, s*.94)], fill=(255, 120, 150))
    for k in range(4):
        by = s*.9 - ((t*120 + k*40) % (s*.45)); d.ellipse([s*.4+k*s*.05, by, s*.43+k*s*.05, by+s*.03], fill=(255, 220, 230))
    for k in range(3):  # steam
        x = s*.38 + k*s*.12; d.arc([x, s*.02 + s*.03*math.sin(t*3+k), x + s*.08, s*.2], 200, 340, fill=PEACH, width=max(2, s//60))
    d.rounded_rectangle([s*.05, s*.45, s*.3, s*.9], s*.04, fill=PEACH)  # sachet
    d.text((s*.175, s*.67), "Her\nDay", font=font(max(6, int(s*.06))), fill=MAROON, anchor="mm", align="center")
    return im

def prod_choc(s, t):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    for k, (x, y) in enumerate([(.1, .45), (.4, .3), (.65, .5)]):
        bx, by = s*x, s*y + s*.02*math.sin(t*3 + k); w = s*.28
        d.rounded_rectangle([bx, by, bx + w, by + w], w*.2, fill=(92, 52, 35))
        d.rounded_rectangle([bx + w*.08, by + w*.08, bx + w*.92, by + w*.92], w*.16, fill=(122, 72, 48))
        d.line([(bx + w*.5, by + w*.1), (bx + w*.5, by + w*.9)], fill=(92, 52, 35), width=max(2, s//80))
        d.line([(bx + w*.1, by + w*.5), (bx + w*.9, by + w*.5)], fill=(92, 52, 35), width=max(2, s//80))
        d.ellipse([bx + w*.15, by + w*.15, bx + w*.35, by + w*.28], fill=(170, 120, 90))
    return im

def prod_ice(s, t):
    im = Image.new("RGBA", (s, s), (0,0,0,0)); d = ImageDraw.Draw(im)
    cols = [(255, 170, 190), (122, 72, 48), (255, 230, 200)]
    for k, (x, y) in enumerate([(.1, .5), (.38, .35), (.62, .52)]):
        cx, cy, r = s*(x + .14), s*y + s*.14 + s*.02*math.sin(t*3 + k), s*.14
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cols[k])
        for j in range(3): d.ellipse([cx - r*.6 + j*r*.5, cy + r*.5, cx - r*.35 + j*r*.5, cy + r*1.05], fill=cols[k])
        d.ellipse([cx - r*.5, cy - r*.6, cx - r*.1, cy - r*.3], fill=(255, 255, 255, 160))
        for j in range(4): d.rectangle([cx - r*.5 + j*r*.3, cy - r*.1, cx - r*.42 + j*r*.3, cy + r*.05], fill=(120, 200, 255))
    return im

PRODUCTS = [("DRINK MIX", prod_drink), ("CHOCO BITES", prod_choc), ("ICE CREAM BITES", prod_ice)]

def sparkle(d, x, y, r, col):
    d.polygon([(x, y - r), (x + r*.25, y - r*.25), (x + r, y), (x + r*.25, y + r*.25), (x, y + r), (x - r*.25, y + r*.25), (x - r, y), (x - r*.25, y - r*.25)], fill=col)

def sc_villain(lt, t, d, frame, arg):
    for r in range(16):
        a = r * math.pi / 8 + t * .8
        d.polygon([(540, 700), (540 + 1000*math.cos(a), 700 + 1000*math.sin(a)), (540 + 1000*math.cos(a + .12), 700 + 1000*math.sin(a + .12))], fill=(150, 20, 40))
    k = ease(lt * 4); cr = crampy(int(120 + 220 * k), t, True)
    frame.alpha_composite(cr, (540 - cr.width//2 + random.randint(-10, 10), 720 - cr.height//2 + random.randint(-10, 10)))

def sc_shed(lt, t, d, frame, arg):
    u = uma(0.8, 0.1, "pain" if lt > .5 else "ok", t); frame.alpha_composite(u, (540 - u.width//2, 680 - u.height//2)); d = ImageDraw.Draw(frame)
    d.ellipse([540 - 150, 560, 540 + 150, 760], outline=RED, width=18)  # the lining
    d.text((540, 380), "THE LINING", font=font(52), fill=PEACH, anchor="mm")
    rnd = random.Random(3)
    for k in range(14):
        x = 540 + rnd.uniform(-60, 60); y = 900 + ((t * 260 + k * 45) % 320) * ease(lt * 3)
        d.ellipse([x - 12, y - 18, x + 12, y + 18], fill=RED)
    d.text((540, 1230), "SHEDS EVERY MONTH", font=font(44), fill=(255, 210, 80), anchor="mm")

def sc_vessel(lt, t, d, frame, arg):
    sq = ease((lt - .2) * 2.5)
    gap = int(190 - 120 * sq * (0.8 + 0.2 * abs(math.sin(t * 6))))
    cy = 720
    d.rounded_rectangle([60, cy - gap - 40, 980, cy - gap], 20, fill=(255, 150, 160))
    d.rounded_rectangle([60, cy + gap, 980, cy + gap + 40], 20, fill=(255, 150, 160))
    for side in (-1, 1):  # muscle pressing
        y = cy + side * (gap + 60 + 80); d.rounded_rectangle([300, y - 60, 780, y + 60], 60, fill=RED)
        d.text((540, y), "CONTRACTION", font=font(34), fill=WHITE, anchor="mm")
    speed = 300 * (1 - .75 * sq)
    for k in range(9):
        x = (t * speed + k * 120) % 1000 + 40
        r = min(46, gap * .45); d.ellipse([x - r, cy - r*.6, x + r, cy + r*.6], fill=(200, 20, 40))
    for k in range(6):  # oxygen bubbles fade
        a = int(255 * (1 - sq))
        if a < 15: break
        x = (t * speed * .8 + k * 170) % 1000 + 40; y = cy - gap * .5 + (k % 2) * gap
        d.ellipse([x - 28, y - 28, x + 28, y + 28], fill=(120, 200, 255))
        d.text((x, y), "O2", font=font(24), fill=(20, 40, 90), anchor="mm")
    d.text((540, 330), "BLOOD VESSEL", font=font(50), fill=PEACH, anchor="mm")
    if sq > .6: outlined(d, (540, 1220), "LESS OXYGEN = PAIN", font(60), (255, 210, 80), 8)

def sc_hormones(lt, t, d, frame, arg):
    x0, x1, y0, y1 = 120, 960, 380, 1060
    d.line([(x0, y1), (x1, y1)], fill=PEACH, width=5); d.line([(x0, y0), (x0, y1)], fill=PEACH, width=5)
    d.text(((x0 + x1)/2, y1 + 45), "YOUR CYCLE  →  DAY 28", font=font(30), fill=PEACH, anchor="mm")
    def est(p): return .35 + .55 * math.exp(-((p - .45) / .1) ** 2) + .3 * math.exp(-((p - .72) / .12) ** 2) - .25 * max(0, (p - .85) / .15)
    def pro(p): return .1 + .75 * math.exp(-((p - .72) / .1) ** 2)
    n = int(100 * min(1, lt * 1.3))
    for fn, col, lab in [(est, (255, 210, 80), "ESTROGEN"), (pro, (255, 140, 160), "PROGESTERONE")]:
        pts = [(x0 + (x1 - x0) * k / 100, y1 - (y1 - y0) * max(0, fn(k / 100))) for k in range(n + 1)]
        if len(pts) > 1: d.line(pts, fill=col, width=10, joint="curve")
        if pts: d.ellipse([pts[-1][0] - 14, pts[-1][1] - 14, pts[-1][0] + 14, pts[-1][1] + 14], fill=col)
        d.text((x0 + 20, y0 - 40 + (0 if lab == "ESTROGEN" else 50)), "● " + lab if False else lab, font=font(30), fill=col)
    if lt > .75:
        k = ease((lt - .75) * 6)
        d.rounded_rectangle([x1 - 230, y0 + 40, x1 - 230 + int(220 * k), y0 + 120], 20, fill=RED)
        if k > .9: d.text((x1 - 120, y0 + 80), "THE DROP", font=font(36), fill=WHITE, anchor="mm")

def sc_mood(lt, t, d, frame, arg):
    u = uma(0.75, 0, "pain", t); frame.alpha_composite(u, (540 - u.width//2, 800 - u.height//2)); d = ImageDraw.Draw(frame)
    for k in range(5):  # rain cloud
        cx = 380 + k * 80; d.ellipse([cx - 90, 360 - (40 if k % 2 else 0), cx + 90, 500], fill=(150, 150, 175))
    for k in range(16):
        x = 330 + (k * 37) % 420; y = 520 + ((t * 500 + k * 70) % 220)
        d.line([(x, y), (x - 8, y + 30)], fill=(120, 200, 255), width=6)
    labels = ["SEROTONIN", "MOOD", "ENERGY"]
    for j, lab in enumerate(labels):
        p = ease((lt - .2 - j * .15) * 5)
        if p <= 0: continue
        x = 180 + j * 360; y = 1150
        d.text((x, y), lab, font=font(34), fill=PEACH, anchor="mm")
        d.text((x, y + 60), "↓" if False else "DOWN", font=font(int(40 * p) + 1), fill=RED, anchor="mm")

def sc_myth(lt, t, d, frame, arg):
    k = ease(lt * 4)
    card = Image.new("RGBA", (860, 560), (0, 0, 0, 0)); cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, 860, 560], 40, fill=(255, 245, 240))
    cd.text((430, 90), "MYTH", font=font(60), fill=RED, anchor="mm")
    words, lines, cur_ = arg.split(), [], ""
    for w in words:
        if len(cur_ + " " + w) > 16: lines.append(cur_); cur_ = w
        else: cur_ = (cur_ + " " + w).strip()
    lines.append(cur_)
    cd.multiline_text((430, 300), "\n".join(f'"{l}"' if len(lines) == 1 else l for l in lines), font=font(68), fill=MAROON, anchor="mm", align="center", spacing=18)
    card = card.rotate(-3 + 2 * math.sin(t * 2), expand=True)
    frame.alpha_composite(card, (540 - card.width // 2, int(720 - card.height // 2 + 300 * (1 - k))))
    if lt > .35:  # BUSTED stamp slams
        sk = ease((lt - .3) * 8); sz = 2.2 - 1.2 * sk
        st = Image.new("RGBA", (620, 190), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([6, 6, 614, 184], 26, outline=(120, 200, 140), width=14)
        sd.text((310, 95), "BUSTED", font=font(120), fill=(120, 200, 140), anchor="mm")
        st = st.resize((int(620 * sz), int(190 * sz))).rotate(-14, expand=True)
        frame.alpha_composite(st, (540 - st.width // 2, 1010 - st.height // 2))

def sc_products(lt, t, d, frame, arg):
    for r in range(3):
        rr = 300 + r * 140 + 20 * math.sin(t * 2 + r)
        d.ellipse([540 - rr, 720 - rr, 540 + rr, 720 + rr], outline=(140, 40, 60), width=4)
    d.text((540, 340), "THE HERDAY KIT", font=font(56), fill=(255, 210, 80), anchor="mm")
    for j, (name, fn) in enumerate(PRODUCTS):
        p = ease((lt - j * .2) * 4)
        if p <= 0: continue
        sz = int(330 * p); im = fn(max(sz, 4), t)
        x = [250, 540, 830][j]; y = [800, 560, 800][j]
        frame.alpha_composite(im, (x - sz // 2, y - sz // 2)); d = ImageDraw.Draw(frame)
        if p > .9:
            d.rounded_rectangle([x - 150, y + 175, x + 150, y + 235], 30, fill=PEACH)
            d.text((x, y + 205), name, font=font(28), fill=MAROON, anchor="mm")
    rnd = random.Random(int(t * 4))
    for k in range(6): sparkle(d, rnd.uniform(100, 980), rnd.uniform(400, 1150), rnd.uniform(12, 26), (255, 230, 150))

def sc_time(lt, t, d, frame, arg):
    which = arg.lower()
    sky = {"morning": (255, 190, 140), "afternoon": (255, 150, 120), "night": (40, 30, 80)}[which]
    d.rounded_rectangle([80, 320, 1000, 1160], 50, fill=sky)
    if which == "night":
        d.ellipse([700, 380, 860, 540], fill=(255, 245, 210)); d.ellipse([650, 360, 810, 520], fill=sky)
        for k in range(12): sparkle(d, 140 + (k * 77) % 800, 380 + (k * 53) % 300, 10 + 4 * math.sin(t * 5 + k), WHITE)
    else:
        sy = 470 if which == "morning" else 420
        for r in range(12):
            a = r * math.pi / 6 + t; d.line([(780 + 95*math.cos(a), sy + 95*math.sin(a)), (780 + 130*math.cos(a), sy + 130*math.sin(a))], fill=(255, 230, 120), width=10)
        d.ellipse([700, sy - 80, 860, sy + 80], fill=(255, 220, 90))
    d.text((140, 420), which.upper(), font=font(76), fill=MAROON if which != "night" else PEACH, anchor="lm")
    fn = {"morning": prod_drink, "afternoon": prod_choc, "night": prod_ice}[which]
    p = ease(lt * 3); im = fn(max(4, int(420 * p)), t)
    frame.alpha_composite(im, (540 - im.width // 2, 820 - im.height // 2))

EXTRA = {"villain": sc_villain, "shed": sc_shed, "vessel": sc_vessel, "hormones": sc_hormones, "mood": sc_mood,
         "myth": sc_myth, "products": sc_products, "time": sc_time}

def scene(i, n, beat, lt, t, d, frame):
    """Per-beat illustrated scene. lt = 0..1 progress in the beat."""
    who = beat["who"] if beat else None
    key = beat["scene"] if beat else "end"
    if key in EXTRA: return EXTRA[key](lt, t, d, frame, beat["arg"])
    if key == "redflag": return scene_redflag(lt, t, d, frame)
    if key == "brand": return scene_brand(lt, t, d, frame)
    i = {"hook": 0, "crowd": 1, "pg": 2, "pgsq": 2, "squeeze": 3, "helps": 4}.get(key, 99)
    if key == "pgsq" and lt > 0.55: i = 3; lt = (lt - .55) / .45
    if i == 0:  # HOOK: presentation at 9 AM + Crampy crashes in
        k = ease(lt * 3)
        d.rounded_rectangle([140, 380, 940, 860], 30, fill=(245, 240, 235))
        d.rectangle([140, 380, 940, 450], fill=(60, 60, 80))
        d.text((540, 415), "Q4_FINAL_presentation.pptx", font=font(32), fill=WHITE, anchor="mm")
        for k2 in range(4):
            h = 80 + k2 * 60; d.rectangle([260 + k2*150, 800 - h, 350 + k2*150, 800], fill=(120, 180, 255))
        d.ellipse([720, 230, 900, 410], fill=WHITE, outline=(60,60,80), width=8)
        a = t * 2; d.line([(810, 320), (810 + 55*math.sin(a), 320 - 55*math.cos(a))], fill=(60,60,80), width=8)
        d.text((620, 320), "9:00 AM", font=font(36), fill=PEACH, anchor="mm")
        cr = crampy(int(150 + 30*math.sin(t*8)), t, True)
        x = int(-300 + 760 * k); frame.alpha_composite(cr, (x, 560))
    elif i == 1:  # millions silently: grid of figures lighting up red
        cols, rows = 7, 6
        lit = int(lt * cols * rows * 1.2)
        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c; x = 150 + c * 130; y = 300 + r * 150
                col = RED if idx < lit else (120, 60, 75)
                d.ellipse([x - 22, y - 60, x + 22, y - 16], fill=col)
                d.polygon([(x, y - 14), (x - 40, y + 50), (x + 40, y + 50)], fill=col)
        d.text((540, 1230), "🤫 SILENTLY" if False else "...SILENTLY", font=font(60), fill=PEACH, anchor="mm")
    elif i == 2:  # prostaglandins attack Uma
        frame.alpha_composite(u := uma(0.75, 0.4 * ease(lt), "pain" if lt > .5 else "ok", t), (540 - u.width//2, 760 - u.height//2))
        for m in range(9):
            a = m * 0.7 + t * 1.5; r = 520 - 300 * ease(lt * 1.3 - m * 0.05)
            x = 540 + r * math.cos(a); y = 760 + r * math.sin(a) * .8
            pts = [(x + 34*math.cos(k*math.pi/3), y + 34*math.sin(k*math.pi/3)) for k in range(6)]
            d.polygon(pts, fill=(255, 210, 80), outline=(120, 80, 0)); d.text((x, y), "PG", font=font(26), fill=(90,40,0), anchor="mm")
        d.text((540, 345), "PROSTAGLANDINS", font=font(56), fill=(255, 210, 80), anchor="mm")
    elif i == 3:  # squeeze squeeze squeeze
        sq = abs(math.sin(lt * math.pi * 3))
        u = uma(0.8, sq, "pain", t); frame.alpha_composite(u, (540 - u.width//2, 780 - u.height//2))
        for side in (-1, 1):  # Crampy's hands crushing
            hx = 540 + side * (440 - 120 * sq)
            d.ellipse([hx - 90, 690, hx + 90, 870], fill=RED)
            for f_ in range(3): d.ellipse([hx - side*70 - 25, 700 + f_*55, hx - side*70 + 25, 745 + f_*55], fill=(200, 30, 50))
        for k in range(10):  # impact lines
            a = k * math.pi / 5 + t; d.line([(540 + 460*math.cos(a), 780 + 460*math.sin(a)), (540 + 560*math.cos(a), 780 + 560*math.sin(a))], fill=(255, 210, 80), width=10)
    elif i == 4:  # what helps: three icons pop in; Crampy flies away
        u = uma(0.55, 0, "ok", t); frame.alpha_composite(u, (540 - u.width//2, 560 - u.height//2))
        labels = [("HEAT", icon_bottle), ("REST", icon_bed), ("MOVE", icon_move)]
        for k, (lab, fn) in enumerate(labels):
            p = ease((lt - k * 0.28) * 5)
            if p <= 0: continue
            s = int(220 * p); ic = fn(max(s, 2)); x = 220 + k * 320
            frame.alpha_composite(ic, (x - s//2, 1000 - s//2))
            d.text((x, 1150), lab, font=font(44), fill=WHITE, anchor="mm")
        kk = ease(lt * 2); cr = crampy(130, t, False).rotate(-t * 600 % 360)
        frame.alpha_composite(cr, (int(700 + 700 * kk), int(250 - 300 * kk)))
    else:  # payoff: HerDay is the solution — phone with the page, Follow gets tapped
        k = ease(lt * 3) if beat else 1
        px, py, pw, ph = 250, int(260 + 500 * (1 - k)), 580, 960
        d.rounded_rectangle([px, py, px + pw, py + ph], 60, fill=(20, 8, 12), outline=PEACH, width=6)
        d.rounded_rectangle([px + 20, py + 20, px + pw - 20, py + ph - 20], 45, fill=(255, 245, 240))
        sx = px + 40
        d.ellipse([sx, py + 60, sx + 120, py + 180], fill=RED)
        u = uma(0.11, 0, "ok", t); frame.alpha_composite(u, (sx + 60 - u.width//2, py + 120 - u.height//2))
        d.text((sx + 140, py + 85), "HerDay", font=font(46), fill=MAROON)
        d.text((sx + 140, py + 145), "Less pain. Better mood.", font=font(24), fill=(140, 90, 100))
        tapped = (lt > 0.55) if beat else True
        bx0, by0 = px + 40, py + 210
        d.rounded_rectangle([bx0, by0, px + pw - 40, by0 + 80], 20, fill=(120, 200, 140) if tapped else RED)
        d.text(((bx0 + px + pw - 40) / 2, by0 + 40), "FOLLOWING" if tapped else "FOLLOW", font=font(36), fill=WHITE, anchor="mm")
        if beat and 0.4 < lt < 0.62:  # finger tap
            fx = (bx0 + px + pw - 40) / 2 + 60; fy = by0 + 50 + int(40 * max(0, 0.55 - lt) * 10)
            d.ellipse([fx - 40, fy - 40, fx + 40, fy + 40], fill=(255, 220, 200), outline=MAROON, width=4)
        tiles = [("MYTH:\nIT'S IN\nYOUR HEAD", RED), ("WHY IT\nHURTS", (255, 190, 195)), ("HEAT\nHELPS", (255, 120, 90)),
                 ("WHEN TO\nSEE A DOC", (120, 130, 220)), ("WHAT TO\nSAY TO HER", (240, 150, 160)), ("DAY 1\nSURVIVAL", MAROON)]
        tw = (pw - 100) // 3
        for j, (txt, col) in enumerate(tiles):
            p = ease((lt - 0.1 - j * 0.06) * 5) if beat else 1
            if p <= 0: continue
            x = px + 40 + (j % 3) * (tw + 10); y = py + 330 + (j // 3) * 300
            d.rounded_rectangle([x, y, x + tw, y + int(280 * p)], 18, fill=col)
            if p > .9: d.multiline_text((x + tw/2, y + 140), txt, font=font(26), fill=WHITE, anchor="mm", align="center")
        for k2 in range(6):
            y = 1250 - ((t * 180 + k2 * 160) % 1100); x = 120 + k2 * 170 + 25 * math.sin(t * 2 + k2)
            d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=(255, 140, 160))

def render(beats, tmp):
    bg = gradient()
    f_cap, f_brand, f_small = font(92), font(54), font(34)
    end_dur = 2.2
    total = sum(b["dur"] for b in beats) + end_dur
    t0 = 0
    for b in beats:
        b["t0"], t0 = t0, t0 + b["dur"]
    nfr = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "20", "-pix_fmt", "yuv420p", f"{tmp}/video.mp4"],
                          stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    pain = 4.0
    for fi in range(nfr):
        t = fi / FPS
        cur = next((b for b in beats if b["t0"] <= t < b["t0"] + b["dur"]), None)
        idx = beats.index(cur) if cur else len(beats)
        lt = (t - cur["t0"]) / cur["dur"] if cur else (t - (total - end_dur)) / end_dur
        villain = cur is not None and cur["who"] == "CRAMPY"
        sk = cur["scene"] if cur else "end"
        target = 9.8 if villain or sk in ("hook", "villain", "squeeze", "pgsq", "vessel") else (7 if sk in ("crowd", "pg", "shed", "hormones", "mood", "myth") else 1)
        pain += (target - pain) * 0.08
        frame = bg.copy().convert("RGBA")
        if villain:
            ov = Image.new("RGBA", (W, H), (230, 57, 70, int(40 + 30 * math.sin(t * 10))))
            frame = Image.alpha_composite(frame, ov)
        d = ImageDraw.Draw(frame)
        scene(idx, len(beats), cur, lt, t, d, frame)
        if lt < 0.06 and idx > 0:  # flash transition
            frame = Image.alpha_composite(frame, Image.new("RGBA", (W, H), (255, 255, 255, int(200 * (1 - lt / 0.06)))))
            d = ImageDraw.Draw(frame)
        d.text((70, 110), "HerDay", font=f_brand, fill=PEACH)
        d.rounded_rectangle([W - 330, 80, W - 60, 150], 35, fill=RED)
        d.ellipse([W - 310, 98, W - 276, 132], fill=PEACH)
        d.text((W - 180, 115), EPLABEL, font=f_small, fill=WHITE, anchor="mm")
        n = len(beats); segw = (W - 140 - 10 * (n - 1)) / n
        for j in range(n):  # progress bar, one segment per section
            x = 70 + j * (segw + 10)
            d.rounded_rectangle([x, 175, x + segw, 187], 6, fill=(120, 60, 75))
            fillw = segw if j < idx else (segw * min(1, lt) if j == idx else 0)
            if fillw > 2: d.rounded_rectangle([x, 175, x + fillw, 187], 6, fill=PEACH)
        if cur:
            hk = ease(lt * 8)
            tag = f"{idx + 1:02d}"
            d.rounded_rectangle([70, 215, 70 + int((110 + d.textlength(cur["sec"], font=font(44))) * hk), 285], 18,
                                fill=RED if cur["sec"] in ("HOOK", "RED FLAG") else (255, 245, 240))
            if hk > .9:
                d.text((95, 250), tag, font=font(44), fill=(255, 210, 80) if cur["sec"] in ("HOOK","RED FLAG") else RED, anchor="lm")
                d.text((170, 250), cur["sec"], font=font(44), fill=WHITE if cur["sec"] in ("HOOK","RED FLAG") else MAROON, anchor="lm")
        # Pain-o-Meter (thin, right edge)
        x0, y0, y1 = W - 70, 500, 1150
        d.rounded_rectangle([x0, y0, x0 + 34, y1], 17, outline=PEACH, width=3)
        lvl = y1 - (y1 - y0) * pain / 10
        d.rounded_rectangle([x0 + 6, lvl, x0 + 28, y1 - 6], 11, fill=RED if pain > 5 else (120, 200, 140))
        d.text((x0 + 17, y0 - 35), f"{pain:.0f}", font=f_small, fill=WHITE, anchor="mm")
        if cur:
            words = cur["text"].split()
            weights = [len(w) + 2 for w in words]; acc, wi = 0, len(words) - 1
            for i, wgt in enumerate(weights):
                acc += wgt
                if lt <= acc / sum(weights): wi = i; break
            line = chunks(words)[wi // 3]; gi = wi // 3
            d.rounded_rectangle([W//2 - 120, 1300, W//2 + 120, 1360], 30, fill=COLOR[cur["who"]])
            d.text((W//2, 1330), "CRAMPY" if villain else "DIDI", font=f_small, fill=(30, 0, 8), anchor="mm")
            fc, gap = f_cap, 28
            sizes = [d.textlength(w.upper(), font=fc) for w in line]
            while sum(sizes) + gap * (len(line) - 1) > W - 140:
                fc = font(fc.size - 6); sizes = [d.textlength(w.upper(), font=fc) for w in line]
            x = W//2 - (sum(sizes) + gap * (len(line) - 1)) / 2
            for j, w in enumerate(line):
                active = gi * 3 + j == wi
                pop = 1.0
                outlined(d, (x + sizes[j]/2, 1480 - (12 if active else 0)), w.upper(), fc, COLOR[cur["who"]] if active else WHITE)
                x += sizes[j] + gap
        else:
            k = ease(lt * 4)
            rnd = random.Random(7)
            for c in range(90):  # confetti burst from the phone
                a = rnd.uniform(0, 2 * math.pi); v = rnd.uniform(400, 1100)
                x = 540 + math.cos(a) * v * lt * 1.6; y = 700 + math.sin(a) * v * lt * 1.6 + 900 * lt * lt
                col = rnd.choice([RED, PEACH, (255, 210, 80), (255, 140, 160), (120, 200, 140)])
                d.rectangle([x, y, x + 18, y + 30], fill=col)
            st = Image.new("RGBA", (760, 150), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
            sd.rounded_rectangle([5, 5, 755, 145], 30, fill=RED, outline=WHITE, width=8)
            sd.text((380, 75), "HERDAY  ·  WELLNESS", font=font(58), fill=WHITE, anchor="mm")
            sc = 0.2 + 0.8 * ease(lt * 5); st = st.resize((int(760 * sc), int(150 * sc))).rotate(-6 + 3 * math.sin(t * 8), expand=True)
            frame.alpha_composite(st, (540 - st.width // 2, 1180 - st.height // 2)); d = ImageDraw.Draw(frame)
            for j, txt in enumerate(["Less pain.", "Better mood.", "More you."]):
                p = ease((lt - j * 0.15) * 4)
                if p > 0: outlined(d, (W//2, 1370 + j * 85), "✓ " + txt if False else txt.upper(), font(int(64 * p) + 1), [RED, (255, 140, 160), PEACH][j], 8)
        d.text((W//2, H - 120), DISCLAIMER, font=f_small, fill=PEACH, anchor="mm")
        ff.stdin.write(frame.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()
    return total

# ---------- 4. audio + mux ----------
def mux(beats, total, tmp, out):
    lst = f"{tmp}/list.txt"
    Path(lst).write_text("".join(f"file '{b['audio']}'\n" for b in beats))
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "44100", "-ac", "2", f"{tmp}/voice.wav")
    # soft synth pad (no copyright): A minor chord, slow tremolo
    pad = ("aevalsrc=0.05*sin(2*PI*220*t)+0.04*sin(2*PI*261.6*t)+0.04*sin(2*PI*329.6*t)"
           "+0.03*sin(2*PI*110*t)*(0.6+0.4*sin(2*PI*0.25*t)):s=44100")
    sh("ffmpeg", "-y", "-f", "lavfi", "-i", pad, "-t", f"{total}", "-ac", "2",
       "-af", f"afade=in:d=1,afade=out:st={total-1.5}:d=1.5", f"{tmp}/music.wav")
    sh("ffmpeg", "-y", "-i", f"{tmp}/video.mp4", "-i", f"{tmp}/voice.wav", "-i", f"{tmp}/music.wav",
       "-filter_complex", "[1:a]volume=1.6[v];[2:a]volume=0.5[m];[v][m]amix=inputs=2:duration=longest[a]",
       "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
       "-t", f"{total}", "-movflags", "+faststart", str(out))

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--preview" in sys.argv
    src = Path(args[0]) if args else ROOT / "episodes" / "ep01.txt"
    global EPLABEL
    num = re.sub(r"\D", "", src.stem) or "1"; EPLABEL = f"EP {int(num):02d}"
    beats = load_script(src)
    OUT.mkdir(exist_ok=True)
    out = OUT / f"herday_{src.stem}{'_preview' if preview else ''}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        print("script ✓"); asyncio.run(tts(beats, tmp, preview)); print("voice ✓")
        total = render(beats, tmp); print("visuals ✓ captions ✓")
        mux(beats, total, tmp, out)
    print(f"→ {out}")

if __name__ == "__main__":
    main()
