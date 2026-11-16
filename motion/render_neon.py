"""A2O SOUL - neon light-trail motion graphics, beat/cut synced (127 BPM).
Sequential render: light trails accumulate frame to frame (long-exposure look)."""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage

W, H, FPS, N = 1280, 720, 24, 325
MONO, TILT, ANTON = 'fonts/monoton.ttf', 'fonts/tiltneon.ttf', 'fonts/anton.ttf'
OUT = 'out_neon'; os.makedirs(OUT, exist_ok=True)
MASKDIR = os.environ.get('MASKDIR', 'bmask')

CYAN = np.array([0.15, 0.95, 1.0], np.float32)
MAG = np.array([1.0, 0.18, 0.78], np.float32)
VIO = np.array([0.55, 0.30, 1.0], np.float32)
WHITE = np.array([1, 1, 1], np.float32)

BEATS = [0.20, 0.91, 1.38, 1.86, 2.33, 2.80, 3.27, 3.75, 4.21, 4.69, 5.17, 5.64, 6.11, 6.57, 7.05,
         7.53, 7.99, 8.46, 8.875, 9.42, 9.88, 10.36, 10.83, 11.31, 11.77, 12.25, 12.50, 13.04, 13.20]
DOWN = [1.86, 3.75, 5.64, 7.53, 9.42, 11.31, 13.20]
CUTS = [8.875, 12.5, 13.04]
SHOT_START = [0, 213, 300, 313]

def shot_of(i):
    s = 0
    for k, st in enumerate(SHOT_START):
        if i >= st: s = k
    return s

def pulse(t, beats, amp=1.0, decay=0.15):
    s = 0
    for b in beats:
        if t >= b: s = max(s, amp * math.exp(-(t - b) / decay))
    return s

def last_beat(t):
    k = 0
    for j, b in enumerate(BEATS):
        if t >= b: k = j
    return k

# ---------------------------------------------------------------- masks
_mc = {}
def raw_mask(i):
    if i not in _mc:
        mp = f'{MASKDIR}/{i+1:04d}.png'
        if not os.path.exists(mp): mp = f'rvm/{i+1:04d}.png'
        _mc[i] = np.asarray(Image.open(mp).convert('L'), np.float32) / 255
        if len(_mc) > 8: _mc.pop(min(_mc))
    return _mc[i]

def mask(i):
    a = raw_mask(i) * 2; w = 2; s = shot_of(i)
    for j in (i - 1, i + 1):
        if 0 <= j < N and shot_of(j) == s: a = a + raw_mask(j); w += 1
    a = np.clip((a / w - 0.16) / 0.68, 0, 1)
    return ndimage.gaussian_filter(a, 0.7)

# ---------------------------------------------------------------- neon text
_fc = {}
def font(p, s):
    if (p, s) not in _fc: _fc[(p, s)] = ImageFont.truetype(p, s)
    return _fc[(p, s)]

_tc = {}
def neon_text(txt, size, col, path=MONO, outline=False, track=0):
    """returns float32 HxWx3 additive light image (core + glow), tight-cropped"""
    k = (txt, size, tuple(col), path, outline, track)
    if k in _tc: return _tc[k]
    f = font(path, size)
    widths = [f.getlength(c) for c in txt]
    tw = int(sum(widths) + track * (len(txt) - 1)); asc, desc = f.getmetrics()
    pad = int(size * 0.35) + 20
    im = Image.new('L', (tw + pad * 2, asc + desc + pad * 2), 0); d = ImageDraw.Draw(im)
    x = pad
    sw = max(2, size // 40)
    for c, wd in zip(txt, widths):
        if outline: d.text((x, pad), c, font=f, fill=0, stroke_width=sw, stroke_fill=255)
        else: d.text((x, pad), c, font=f, fill=255)
        x += wd + track
    a = np.asarray(im, np.float32) / 255
    core = ndimage.gaussian_filter(a, 0.8)
    g1 = ndimage.gaussian_filter(a, size * 0.03 + 2) * 2.2
    g2 = ndimage.gaussian_filter(a, size * 0.10 + 6) * 1.6
    light = core[..., None] * (0.55 * WHITE + 0.45 * col) + (g1 + g2)[..., None] * col
    ys, xs = np.nonzero((g2 + core) > 0.01)
    light = light[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    _tc[k] = light
    return light

def fit_neon(txt, width, col, **kw):
    base = neon_text(txt, 120, col, **kw)
    return neon_text(txt, max(12, int(120 * width / base.shape[1] * 1.0)), col, **kw)

def add(buf, light, cx, cy, gain=1.0, scale=1.0):
    if gain <= 0.003: return
    if abs(scale - 1) > 0.003:
        h, w = light.shape[:2]
        light = np.stack([np.asarray(Image.fromarray(light[..., c]).resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)) for c in range(3)], -1)
    h, w = light.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(W, x0 + w), min(H, y0 + h)
    if dx1 <= dx0 or dy1 <= dy0: return
    buf[dy0:dy1, dx0:dx1] += light[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0] * gain

def flicker(t, t0, dur=0.16, seed=0):
    """neon tube turning on: stutter then steady"""
    u = t - t0
    if u < 0: return 0
    if u >= dur: return 1
    r = np.random.default_rng(seed + int(u * 96))
    return float(r.random() > 0.35) * (0.4 + 0.6 * u / dur)

# ---------------------------------------------------------------- scene elements
def neon_grid(t, horizon=400, strength=0.35, col=VIO):
    L = Image.new('L', (W, H), 0); d = ImageDraw.Draw(L)
    vx = W / 2
    for k in range(-14, 15):
        d.line([(vx + k * 18, horizon), (vx + k * 260, H + 40)], fill=255, width=2)
    off = (t * 1.6) % 1
    for k in range(14):
        z = k + 1 - off
        y = horizon + 260 / z ** 1.0 * 0.9 if z > 0 else H + 10
        if horizon < y < H + 10: d.line([(0, y), (W, y)], fill=255, width=2)
    a = np.asarray(L, np.float32) / 255
    fade = np.clip((np.arange(H)[:, None] - horizon) / 220, 0, 1)
    a = a * fade
    glow = ndimage.gaussian_filter(a, 4) * 2.5
    return (a * 0.8 + glow)[..., None] * col * strength

def lasers(t, t0, col, n=5):
    u = t - t0
    if u < 0 or u > 0.45: return None
    L = Image.new('L', (W, H), 0); d = ImageDraw.Draw(L)
    for k in range(n):
        ang = math.radians(-60 + k * 30 + u * 120 * (1 if k % 2 else -1))
        ox = W * (0.1 if k % 2 else 0.9); oy = -10
        d.line([(ox, oy), (ox + math.sin(ang) * 2000, oy + math.cos(ang) * 2000)], fill=255, width=3)
    a = np.asarray(L, np.float32) / 255
    a = (a + ndimage.gaussian_filter(a, 6) * 3) * (1 - u / 0.45)
    return a[..., None] * col

def boxes_from(a):
    small = a[::8, ::8] > 0.45
    small = ndimage.binary_closing(small, iterations=2)
    lab, n = ndimage.label(small)
    out = []
    for k, sl in enumerate(ndimage.find_objects(lab)):
        area = (lab[sl] == k + 1).sum()
        if area < 40: continue
        out.append((area, (sl[1].start * 8, sl[0].start * 8, sl[1].stop * 8, sl[0].stop * 8)))
    out.sort(reverse=True)
    return sorted([b for _, b in out[:2]])

# ---------------------------------------------------------------- main
def run(frames=None):
    trail = np.zeros((H, W, 3), np.float32)
    prev = None
    for i in range(N):
        if frames is not None and i > max(frames): break
        t = i / FPS
        a = mask(i)
        if i in SHOT_START:
            trail *= 0.0; prev = None
        # ---- light trail accumulation (computed every frame for continuity)
        er = ndimage.grey_erosion(a, size=(5, 5))
        edge = np.clip(a - er, 0, 1)
        motion = np.clip(a - prev, 0, 1) if prev is not None else np.zeros_like(a)
        motion = ndimage.gaussian_filter(motion, 1.2)
        prev = a
        k = last_beat(t)
        hue = [CYAN, MAG, VIO][k % 3] if t < 8.875 else [MAG, CYAN][k % 2]
        boost = 1 + 1.5 * pulse(t, BEATS, 1, 0.12)
        decay = 0.80 if 5.64 <= t < 8.875 else 0.74
        trail = trail * decay + (edge * 0.22 + motion * 1.1)[..., None] * hue * boost
        if frames is not None and i not in frames: continue

        fr = np.asarray(Image.open(f'frames/{i+1:04d}.png').convert('RGB'), np.float32) / 255
        # ---- base: deep stage, person kept with cool contrast
        stage = fr * np.array([0.35, 0.38, 0.55], np.float32)
        person = np.clip((fr - 0.03) * 1.15, 0, 1) * np.array([0.95, 0.97, 1.05], np.float32)
        img = stage * (1 - a[..., None]) + person * a[..., None]

        behind = np.zeros((H, W, 3), np.float32)
        front = np.zeros((H, W, 3), np.float32)
        sh = shot_of(i)

        if sh == 0 or sh == 1:
            behind += neon_grid(t, 400 if sh == 0 else 380, 0.30 + 0.5 * pulse(t, DOWN, 1, 0.2), VIO if sh == 0 else MAG * 0.8)

        # ===== 0.20-1.86: neon A2O / SOUL flicker on behind
        if 0.20 <= t < 0.91:
            add(behind, fit_neon('A2O', 1050, MAG), W / 2, H * 0.44, flicker(t, 0.20, 0.2, 1))
        if 0.91 <= t < 1.86:
            add(behind, fit_neon('SOUL', 1150, CYAN), W / 2, H * 0.44, flicker(t, 0.91, 0.2, 2))
            if t >= 1.38: add(front, neon_text('A2O', 40, MAG, TILT), W * 0.86, H * 0.86, flicker(t, 1.38, 0.1, 3))
        # ===== 1.86-2.33: lockup slam
        if 1.86 <= t < 2.33:
            add(behind, fit_neon('A2O SOUL', 1150, MAG, path=TILT), W / 2, H * 0.45, 1 + pulse(t, [1.86], 0.8, 0.1))
        # ===== 2.33-3.75: words
        for kk, (t0, wd, c) in enumerate([(2.33, 'FEEL', CYAN), (2.80, 'THE', MAG), (3.27, 'BEAT', CYAN)]):
            t1 = [2.80, 3.27, 3.75][kk]
            if t0 <= t < t1:
                add(front, neon_text(wd, 120, c, TILT), W / 2, H * 0.80, flicker(t, t0, 0.08, 10 + kk))
        # ===== 3.75-5.64: lasers + outline SOUL behind
        if 3.75 <= t < 5.64:
            add(behind, fit_neon('SOUL', 1100, VIO, path=ANTON, outline=True), W / 2, H * 0.45, 0.9 + pulse(t, [4.21, 4.69, 5.17], 0.6, 0.12))
            for kk, b in enumerate([3.75, 4.21, 4.69, 5.17]):
                L = lasers(t, b, [CYAN, MAG][kk % 2])
                if L is not None: behind += L
            tags = [(3.75, 'A2O'), (4.21, 'SOUL'), (4.69, 'ON THE'), (5.17, 'BEAT')]
            for kk, (t0, wd) in enumerate(tags):
                t1 = tags[kk + 1][0] if kk + 1 < len(tags) else 5.64
                if t0 <= t < t1: add(front, neon_text(wd, 54, MAG, TILT), W * 0.84, H * 0.88, flicker(t, t0, 0.06, 20 + kk))
        # ===== 5.64-7.53: HUD tracking brackets
        if 5.64 <= t < 7.53:
            L = Image.new('L', (W, H), 0); d = ImageDraw.Draw(L)
            for kk, (x0, y0, x1, y1) in enumerate(boxes_from(a)):
                if t < 5.64 + 0.47 * kk: continue
                x0 -= 10; y0 -= 10; x1 += 10; y1 += 10; c = 26
                for (px, py, sx, sy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
                    d.line([(px, py), (px + c * sx, py)], fill=255, width=3); d.line([(px, py), (px, py + c * sy)], fill=255, width=3)
                add(front, neon_text(f'SOUL_0{kk+1}', 30, CYAN, TILT), min(W - 80, x1 + 70), max(20, y0 + 12), 1)
            la = np.asarray(L, np.float32) / 255
            front += (la + ndimage.gaussian_filter(la, 3) * 2)[..., None] * CYAN
            for kk, (t0, wd) in enumerate([(5.64, 'A2O'), (6.11, 'SOUL'), (6.57, 'IN MOTION')]):
                if t >= t0: add(front, neon_text(wd, 58, MAG, TILT), 70 + neon_text(wd, 58, MAG, TILT).shape[1] / 2, 70 + kk * 64, flicker(t, t0, 0.08, 30 + kk))
        # ===== 7.53-8.875: A / 2 / O
        for kk, (t0, ch, c) in enumerate([(7.53, 'A', MAG), (7.99, '2', CYAN), (8.46, 'O', MAG)]):
            t1 = [7.99, 8.46, 8.875][kk]
            if t0 <= t < t1:
                add(behind, neon_text(ch, 560, c, MONO), W / 2, H * 0.47, flicker(t, t0, 0.1, 40 + kk), 1 + 0.15 * (t - t0))
        # ===== 8.875-12.5: duo, outline marquee rows + captions
        if 8.875 <= t < 12.5:
            u = t - 8.875
            row = neon_text('A2O SOUL  A2O SOUL  A2O SOUL  A2O SOUL  ', 170, MAG, ANTON, outline=True)
            unit = row.shape[1] / 4
            add(behind, row, W / 2 - (u * 220) % unit + unit * 0.5, H * 0.26, 0.85 + pulse(t, BEATS, 0.5, 0.1))
            row2 = neon_text('A2O SOUL  A2O SOUL  A2O SOUL  A2O SOUL  ', 170, CYAN, ANTON, outline=True)
            add(behind, row2, W / 2 + (u * 220) % unit - unit * 0.5, H * 0.66, 0.75 + pulse(t, BEATS, 0.5, 0.1))
            caps = [(9.42, 'A2O', CYAN), (9.88, 'SOUL', MAG), (10.36, 'STAY', CYAN), (10.83, 'IN', MAG), (11.31, 'SOUL', CYAN)]
            for kk, (t0, wd, c) in enumerate(caps):
                t1 = caps[kk + 1][0] if kk + 1 < len(caps) else 11.77
                if t0 <= t < t1: add(front, neon_text(wd, 110, c, TILT), W / 2, H * 0.86, flicker(t, t0, 0.07, 50 + kk))
            for kk, b in enumerate([11.31, 11.77, 12.25]):
                L = lasers(t, b, [MAG, CYAN, VIO][kk], 6)
                if L is not None: behind += L
            if 11.77 <= t < 12.5:
                add(front, neon_text('A2O SOUL', 110, WHITE * 0.6 + MAG * 0.4, TILT), W / 2, H * 0.86, flicker(t, 11.77, 0.08, 60))
        # ===== 12.5-13.04: close-up, big A2O behind
        if 12.5 <= t < 13.04:
            add(behind, fit_neon('A2O', 900, CYAN, path=MONO), W / 2, H / 2, flicker(t, 12.5, 0.1, 70), 1 + 0.2 * (t - 12.5))
        # ===== 13.04-end: final neon sign
        if t >= 13.04:
            add(behind, fit_neon('A2O', 1000, MAG, path=MONO), W / 2, H * 0.42, flicker(t, 13.04, 0.12, 80))
            add(front, neon_text('S O U L', 70, CYAN, TILT), W / 2, H * 0.88, flicker(t, 13.20, 0.1, 81))

        # ---- composite (additive light)
        occl = 1 - a[..., None] * 0.92
        img = img + (behind + trail) * occl
        # neon rim light on the dancers
        img = img + ndimage.gaussian_filter(edge, 1.2)[..., None] * hue * 0.9
        img = img + front
        # bloom
        br = np.clip(img - 0.75, 0, None)
        img = img + np.stack([ndimage.gaussian_filter(br[..., c], 10) for c in range(3)], -1) * 0.8

        # punch zoom + glitch on downbeats & cuts
        hit = pulse(t, DOWN + CUTS, 1, 0.10)
        img = np.clip(img, 0, 1)
        if t < 0.15: img *= t / 0.15
        for c in CUTS:
            if c <= t < c + 2 / FPS: img = img + (1 - img) * (0.8 if t < c + 1 / FPS else 0.35)
        out = Image.fromarray((img * 255).astype(np.uint8))
        z = 1 + 0.06 * hit
        if z > 1.002:
            zw, zh = int(W * z), int(H * z)
            out = out.resize((zw, zh), Image.BICUBIC).crop(((zw - W) // 2, (zh - H) // 2, (zw - W) // 2 + W, (zh - H) // 2 + H))
        o = np.asarray(out).copy()
        sp = int(2 + 14 * hit)
        o[..., 0] = np.roll(o[..., 0], sp, 1); o[..., 2] = np.roll(o[..., 2], -sp, 1)
        if hit > 0.35:  # slice glitch
            r = np.random.default_rng(i)
            for _ in range(6):
                y = r.integers(0, H - 40); hgt = r.integers(6, 40)
                o[y:y + hgt] = np.roll(o[y:y + hgt], int(r.integers(-60, 60) * hit), 1)
        o[::2] = (o[::2] * 0.94).astype(np.uint8)  # faint scanlines
        Image.fromarray(o).save(f'{OUT}/{i+1:04d}.png')
        print(i, flush=True) if i % 25 == 0 else None

if __name__ == '__main__':
    fr = set(int(x) for x in sys.argv[1:]) if len(sys.argv) > 1 else None
    if fr:  # only render up to the highest requested frame
        N_ = max(fr) + 1
        globals()['N'] = 325
    run(fr)
