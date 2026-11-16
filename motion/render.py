import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from scipy import ndimage

W, H, FPS = 1280, 720, 24
N = 325
ANTON = 'fonts/anton.ttf'
ARCH = 'fonts/archivo.ttf'
RED = (232, 28, 36)
BLUE = (30, 60, 225)
WHITE = (255, 255, 255)
YEL = (255, 222, 0)
OUT = 'out'
os.makedirs(OUT, exist_ok=True)

_fc = {}
def font(path, size):
    k = (path, size)
    if k not in _fc: _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]

_tc = {}
def text_img(txt, size, fill=WHITE, path=ANTON, stroke=0, stroke_fill=(0, 0, 0), shadow=False, outline_only=False, track=0):
    k = (txt, size, fill, path, stroke, stroke_fill, shadow, outline_only, track)
    if k in _tc: return _tc[k]
    f = font(path, size)
    # measure with tracking
    widths = [f.getlength(c) for c in txt]
    tw = int(sum(widths) + track * (len(txt) - 1)) + stroke * 2 + 20
    asc, desc = f.getmetrics()
    th = asc + desc + stroke * 2 + 20
    im = Image.new('RGBA', (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 10 + stroke
    for c, w in zip(txt, widths):
        if outline_only:
            d.text((x, 10 + stroke), c, font=f, fill=(0, 0, 0, 0), stroke_width=stroke, stroke_fill=fill)
        else:
            d.text((x, 10 + stroke), c, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        x += w + track
    im = im.crop(im.getbbox())
    if shadow:
        sh = Image.new('RGBA', (im.width + 16, im.height + 16), (0, 0, 0, 0))
        a = im.split()[3]
        blk = Image.new('RGBA', im.size, (0, 0, 0, 170)); blk.putalpha(a.point(lambda v: v * 0.66))
        sh.alpha_composite(blk, (8, 8))
        sh = sh.filter(ImageFilter.GaussianBlur(4))
        sh.alpha_composite(im, (2, 2))
        im = sh
    _tc[k] = im
    return im

def place(layer, im, cx, cy, scale=1.0, rot=0, alpha=1.0):
    if scale <= 0.01 or alpha <= 0: return
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    if rot: im = im.rotate(rot, Image.BICUBIC, expand=True)
    if alpha < 1:
        im = im.copy(); im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    paste_clip(layer, im, int(cx - im.width / 2), int(cy - im.height / 2))

def paste_clip(layer, im, x, y):
    tmp = Image.new('RGBA', layer.size, (0, 0, 0, 0))
    tmp.paste(im, (x, y), im)
    layer.alpha_composite(tmp)

def fit_text(txt, target_w, fill, **kw):
    base = text_img(txt, 200, fill, **kw)
    s = target_w / base.width
    return text_img(txt, max(10, int(200 * s)), fill, **kw)

# ---------- animation helpers
def pop(t, t0, dur=0.12, over=1.18):
    """scale for a pop-in: 0 -> overshoot -> 1"""
    u = (t - t0) / dur
    if u < 0: return 0
    if u >= 1:
        return 1.0
    if u < 0.6: return over * (u / 0.6) ** 0.7
    return over + (1 - over) * ((u - 0.6) / 0.4)

def punch(t, beats, amp=0.06, decay=0.18):
    s = 0
    for b in beats:
        if t >= b: s = max(s, amp * math.exp(-(t - b) / decay))
    return s

def active(t, a, b): return a <= t < b

# ---------- timing (from audio + cut analysis)
DOWN = [1.86, 3.75, 5.64, 7.53, 9.42, 11.31, 13.20]
BEATS = [0.20, 0.91, 1.38, 1.86, 2.33, 2.80, 3.27, 3.75, 4.21, 4.69, 5.17, 5.64, 6.11, 6.57, 7.05,
         7.53, 7.99, 8.46, 8.875, 9.42, 9.88, 10.36, 10.83, 11.31, 11.77, 12.25, 12.50, 13.04, 13.20]
CUTS = [8.875, 12.5, 13.04]

def star_poly(cx, cy, r1, r2, n, rot=0):
    pts = []
    for i in range(n * 2):
        r = r1 if i % 2 == 0 else r2
        a = rot + math.pi * i / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def mask_boxes(m):
    small = m.resize((160, 90))
    a = np.array(small) > 110
    a = ndimage.binary_closing(a, iterations=2)
    lab, n = ndimage.label(a)
    objs = ndimage.find_objects(lab)
    boxes = []
    for i, sl in enumerate(objs):
        area = (lab[sl] == i + 1).sum()
        if area < 40: continue
        y0, y1 = sl[0].start * 8, sl[0].stop * 8
        x0, x1 = sl[1].start * 8, sl[1].stop * 8
        boxes.append((area, (x0, y0, x1, y1)))
    boxes.sort(reverse=True)
    return [b for _, b in boxes[:2]]

prev_boxes = None

def render(i):
    global prev_boxes
    t = i / FPS
    fr = Image.open(f'frames/{i+1:04d}.png').convert('RGB')
    m = Image.open(f'masks/{i+1:04d}.png').convert('L')

    # grade: punchier contrast
    arr = np.asarray(fr).astype(np.float32)
    arr = np.clip((arr - 8) * 1.12, 0, 255)
    base = Image.fromarray(arr.astype(np.uint8)).convert('RGBA')

    behind = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    front = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    bg_fill = None  # optional flat background replacing the dark stage

    # ===== 0.20 - 1.86 : giant A2O / SOUL behind the dancer
    if active(t, 0.20, 0.91):
        im = fit_text('A2O', 1180, WHITE)
        place(behind, im, W / 2, H / 2, pop(t, 0.20, 0.14, 1.12) * (1 + 0.04 * (t - 0.2)))
    if active(t, 0.91, 1.86):
        im = fit_text('SOUL', 1220, RED)
        place(behind, im, W / 2, H / 2, pop(t, 0.91, 0.14, 1.12) * (1 + 0.03 * (t - 0.91)))
        if t >= 1.38:  # off-beat accent: small white tag
            tg = text_img(' A2O ', 40, WHITE, path=ARCH)
            box = Image.new('RGBA', (tg.width + 24, tg.height + 18), RED + (255,)); box.alpha_composite(tg, (12, 9))
            place(front, box, W * 0.80, H * 0.82, pop(t, 1.38, 0.08))

    # ===== 1.86 - 2.33 : red flash + lockup
    if active(t, 1.86, 2.33):
        bg_fill = RED
        u = t - 1.86
        im = fit_text('A2O SOUL', 1100, WHITE)
        place(behind, im, W / 2, H / 2, pop(t, 1.86, 0.1, 1.2))

    # ===== 2.33 - 3.75 : word-by-word captions (reference caption style)
    words = [(2.33, 'FEEL'), (2.80, 'THE'), (3.27, 'BEAT')]
    for k, (t0, w) in enumerate(words):
        t1 = words[k + 1][0] if k + 1 < len(words) else 3.75
        if active(t, t0, t1):
            im = text_img(w, 120, WHITE, stroke=3, shadow=True)
            place(front, im, W / 2, H * 0.62, pop(t, t0, 0.1, 1.25))
    if active(t, 2.33, 3.75):
        sm = text_img('A2O SOUL', 34, WHITE, path=ARCH, track=6)
        place(front, sm, 150, 50, 1, alpha=0.9)

    # ===== 3.75 - 5.64 : comic starburst + red SOUL behind + changing tags
    if active(t, 3.75, 5.64):
        bg_fill = (244, 244, 240)
        d = ImageDraw.Draw(behind)
        sc = pop(t, 3.75, 0.12, 1.15)
        rot = (t - 3.75) * 0.25
        d.polygon(star_poly(W * 0.30, H * 0.48, 470 * sc, 250 * sc, 14, rot), fill=BLUE)
        # diagonal blue stripe
        d.polygon([(0, H * 0.78), (W, H * 0.30), (W, H * 0.38), (0, H * 0.86)], fill=BLUE)
        for (sx, sy, r, ph) in [(0.88, 0.12, 50, 0.3), (0.10, 0.85, 40, 1.1), (0.62, 0.90, 30, 2.0)]:
            d.polygon(star_poly(W * sx, H * sy, r * sc, r * 0.45 * sc, 5, ph + t * 1.5), fill=RED)
        im = fit_text('SOUL', 760, RED)
        place(behind, im, W * 0.66, H * 0.47, pop(t, 3.75, 0.14, 1.2) * (1 + punch(t, [4.69], 0.08)))
        tags = [(3.75, 'A2O'), (4.21, 'SOUL'), (4.69, 'ON THE'), (5.17, 'BEAT')]
        for k, (t0, w) in enumerate(tags):
            t1 = tags[k + 1][0] if k + 1 < len(tags) else 5.64
            if active(t, t0, t1):
                tg = text_img(w, 34, WHITE, path=ARCH)
                box = Image.new('RGBA', (tg.width + 22, tg.height + 16), RED + (255,)); box.alpha_composite(tg, (11, 8))
                place(front, box, W * 0.80, H * 0.86, pop(t, t0, 0.08))
        dn = text_img('NO LIMIT', 22, BLUE, path=ARCH, track=3)
        place(front, dn, 40 + dn.width / 2, 36)

    # ===== 5.64 - 7.53 : tracking boxes "USE YOUR SHOT" style
    if active(t, 5.64, 7.53):
        lines = [(5.64, 'A2O'), (6.11, 'SOUL'), (6.57, 'IN MOTION')]
        y = 60
        for t0, w in lines:
            if t >= t0:
                im = text_img(w, 64, WHITE, path=ARCH)
                s = pop(t, t0, 0.08, 1.15)
                place(front, im, 40 + im.width * s / 2, y + im.height / 2, s)
            y += 74
        boxes = mask_boxes(m)
        if boxes: prev_boxes = boxes
        boxes = boxes or prev_boxes or []
        d = ImageDraw.Draw(front)
        labels = ['01 - DANCER', '02 - DANCER']
        for k, (x0, y0, x1, y1) in enumerate(sorted(boxes)):
            if t < 5.64 + 0.47 * k: continue
            d.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], outline=RED, width=3)
            # corner ticks
            for (cx, cy) in [(x0 - 6, y0 - 6), (x1 + 6, y0 - 6), (x0 - 6, y1 + 6), (x1 + 6, y1 + 6)]:
                d.rectangle([cx - 5, cy - 5, cx + 5, cy + 5], fill=RED)
            tg = text_img(labels[k % 2], 22, WHITE, path=ARCH)
            box = Image.new('RGBA', (tg.width + 14, tg.height + 10), RED + (255,)); box.alpha_composite(tg, (7, 5))
            front.alpha_composite(box, (min(W - box.width, max(0, x1 + 10)), max(0, y0 - 6)))
            # head tag on beats
            if t >= 6.57:
                tg2 = text_img('SOUL', 22, WHITE, path=ARCH)
                b2 = Image.new('RGBA', (tg2.width + 14, tg2.height + 10), RED + (255,)); b2.alpha_composite(tg2, (7, 5))
                front.alpha_composite(b2, (max(0, x0 - b2.width - 12), min(H - b2.height, (y0 + y1) // 2)))
                d.line([(x0 - 12, (y0 + y1) // 2 + 14), (x0 - 6, (y0 + y1) // 2 + 14)], fill=RED, width=2)

    # ===== 7.53 - 8.875 : build-up  A / 2 / O  behind, then SOUL rush
    seq = [(7.53, 'A', RED), (7.99, '2', WHITE), (8.46, 'O', RED)]
    for k, (t0, w, c) in enumerate(seq):
        t1 = seq[k + 1][0] if k + 1 < len(seq) else 8.875
        if active(t, t0, t1):
            im = text_img(w, 900, c)
            s = pop(t, t0, 0.1, 1.15) * (0.82 + 0.25 * (t - t0))
            place(behind, im, W / 2, H / 2 + 30, s)
    if active(t, 7.53, 8.875):
        sm = text_img('A2O SOUL', 34, WHITE, path=ARCH, track=6)
        place(front, sm, W / 2, H - 40, 1)

    # ===== 8.875 - 12.5 : marquee rows behind duo, beat pulses
    if active(t, 8.875, 12.5):
        u = t - 8.875
        row = '  A2O SOUL  ' * 6
        r1 = text_img(row, 230, RED, outline_only=False)
        r2 = text_img(row, 230, WHITE, outline_only=True, stroke=3)
        unit = r1.width / 6
        off = (u * 260) % unit
        sc = 1 + punch(t, [9.42, 10.36, 11.31], 0.05)
        paste_clip(behind, r1, int(-off - unit), int(H * 0.30 - r1.height / 2))
        paste_clip(behind, r2, int(off - 2 * unit), int(H * 0.68 - r2.height / 2))
        caps = [(9.42, 'A2O'), (9.88, 'SOUL'), (10.36, 'STAY'), (10.83, 'IN'), (11.31, 'SOUL')]
        for k, (t0, w) in enumerate(caps):
            t1 = caps[k + 1][0] if k + 1 < len(caps) else 11.77
            if active(t, t0, t1):
                im = text_img(w, 110, WHITE, stroke=3, shadow=True)
                place(front, im, W / 2, H * 0.80, pop(t, t0, 0.1, 1.25))
        # colour block shapes on beats (reference: flat polygons popping in)
        d = ImageDraw.Draw(front)
        shapes = [(11.31, BLUE, [(0, 0), (380, 0), (250, 260), (0, 330)]),
                  (11.77, YEL, [(W, H), (W - 420, H), (W - 260, H - 300), (W, H - 360)]),
                  (12.25, RED, [(W, 0), (W - 360, 0), (W - 200, 240), (W, 300)])]
        for t0, c, poly in shapes:
            if t0 <= t < t0 + 0.30:
                d.polygon(poly, fill=c + (235,))
        if active(t, 11.77, 12.5):
            im = text_img('A2O SOUL', 120, WHITE, stroke=3, shadow=True)
            place(front, im, W / 2, H * 0.80, pop(t, 11.77, 0.1, 1.2))

    # ===== 12.5 - 13.04 : close-up, RGB split + big A2O in front
    rgb_split = 0
    if active(t, 12.5, 13.04):
        rgb_split = int(14 * math.exp(-(t - 12.5) / 0.15)) + 3
        im = fit_text('A2O', 700, WHITE, stroke=0)
        place(behind, im, W / 2, H / 2, pop(t, 12.5, 0.1, 1.15) * (1 + 0.15 * (t - 12.5)), alpha=0.95)

    # ===== 13.04 - end : final lockup
    if t >= 13.04:
        bg_fill = RED
        im = fit_text('A2O', 900, WHITE)
        place(behind, im, W / 2, H * 0.44, pop(t, 13.04, 0.1, 1.15) * (1 + punch(t, [13.20], 0.06)))
        im2 = text_img('S  O  U  L', 70, WHITE, path=ARCH)
        place(front, im2, W / 2, H * 0.88, pop(t, 13.20, 0.1, 1.2))

    # ---------- composite: base -> (flat bg) -> behind text -> person -> front
    comp = base.copy()
    if bg_fill is not None:
        # replace stage background with flat colour, keep people
        flat = Image.new('RGBA', (W, H), bg_fill + (255,))
        comp = Image.composite(base, flat, m)
    comp.alpha_composite(behind)
    person = base.copy(); person.putalpha(m.point(lambda v: 0 if v < 40 else min(255, int((v - 40) * 1.6))))
    comp.alpha_composite(person)
    comp.alpha_composite(front)

    # camera punch on downbeats & cuts
    z = 1 + punch(t, DOWN + CUTS, 0.07, 0.16)
    shake = punch(t, DOWN + CUTS, 1.0, 0.10)
    if z > 1.001 or shake > 0.05:
        dx = int(math.sin(i * 2.3) * 12 * shake); dy = int(math.cos(i * 1.7) * 10 * shake)
        zw, zh = int(W * z), int(H * z)
        comp = comp.resize((zw, zh), Image.BICUBIC)
        x0 = (zw - W) // 2 + dx; y0 = (zh - H) // 2 + dy
        x0 = max(0, min(zw - W, x0)); y0 = max(0, min(zh - H, y0))
        comp = comp.crop((x0, y0, x0 + W, y0 + H))

    out = comp.convert('RGB')
    if rgb_split:
        r, g, b = out.split()
        r = ImageChops.offset(r, rgb_split, 0); b = ImageChops.offset(b, -rgb_split, 0)
        out = Image.merge('RGB', (r, g, b))
    # white flash on cuts (2 frames)
    for c in CUTS[:1]:
        if c <= t < c + 2 / FPS:
            out = Image.blend(out, Image.new('RGB', (W, H), WHITE), 0.85 if t < c + 1 / FPS else 0.4)
    out.save(f'{OUT}/{i+1:04d}.png')

if __name__ == '__main__':
    idx = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else range(N)
    for i in idx: render(i)
