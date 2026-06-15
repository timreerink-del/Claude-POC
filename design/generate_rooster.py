"""
Engraved Dawn — screaming rooster, stippled, in a circle.
Builds a shaded grayscale density map of a rooster head/neck, then deposits
blue-noise stipple dots whose size/spacing follow that density. One ink (Abyss
navy) on a quiet field, clipped to a perfect circle.
"""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

random.seed(7)
np.random.seed(7)

W = 2048                      # working / supersample resolution
INK = (10, 42, 87)           # Abyss navy  #0A2A57
FIELD = (245, 249, 254)      # near-white cool field
RING = (10, 42, 87)

# ---------------------------------------------------------------- geometry ---
# Design in normalized [0,1] space, rooster facing LEFT. Helpers scale to W.
def P(x, y):
    return (x * W, y * W)

def catmull(points, samples=24, closed=True):
    """Smooth a list of (x,y) control points into a dense polygon."""
    pts = [np.array(p, float) for p in points]
    n = len(pts)
    out = []
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        for t in np.linspace(0, 1, samples, endpoint=False):
            t2, t3 = t * t, t * t * t
            a = 2 * p1
            b = (p2 - p0) * t
            c = (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
            d = (-p0 + 3 * p1 - 3 * p2 + p3) * t3
            out.append(tuple(0.5 * (a + b + c + d)))
    return out

# --- silhouette control points (clockwise), facing left -------------------
# Comb spikes are kept as sharp corners; smoothing samples low there.
upper_beak_tip = (0.150, 0.470)
sil = [
    upper_beak_tip,
    (0.300, 0.402),            # upper beak top base
    (0.378, 0.372),            # forehead
    (0.398, 0.300),            # comb front base
    # ---- comb crown (sharp spikes) ----
    (0.410, 0.150), (0.452, 0.262),
    (0.486, 0.120), (0.534, 0.250),
    (0.566, 0.140), (0.612, 0.250),
    (0.648, 0.150), (0.700, 0.262),
    (0.742, 0.182), (0.770, 0.300),
    # ---- back of head / neck ----
    (0.806, 0.404),
    (0.818, 0.520),
    (0.792, 0.636),
    (0.742, 0.748),            # trailing neck feathers
    (0.660, 0.836),
    (0.566, 0.872),            # bottom of neck
    (0.486, 0.836),
    (0.452, 0.756),            # front of neck
    # ---- wattle (hangs below chin) ----
    (0.430, 0.690),
    (0.388, 0.792), (0.330, 0.812), (0.296, 0.742), (0.318, 0.640),
    (0.348, 0.566),            # chin
    # ---- lower beak + open mouth notch (wide scream) ----
    (0.300, 0.612),            # lower beak underside
    (0.232, 0.600),            # lower beak tip
    (0.300, 0.560),            # lower beak top
    (0.372, 0.520),            # mouth back corner (deep inner notch)
    (0.300, 0.486),            # upper beak underside
]

# spike indices (kept sharp = fewer smoothing samples around them)
poly = []
sharp = {4, 6, 8, 10, 12}     # comb tips
n = len(sil)
for i in range(n):
    p0 = np.array(sil[(i - 1) % n], float)
    p1 = np.array(sil[i], float)
    p2 = np.array(sil[(i + 1) % n], float)
    p3 = np.array(sil[(i + 2) % n], float)
    samples = 4 if (i in sharp or (i + 1) % n in sharp) else 20
    for t in np.linspace(0, 1, samples, endpoint=False):
        t2, t3 = t * t, t * t * t
        a = 2 * p1
        b = (p2 - p0) * t
        c = (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
        d = (-p0 + 3 * p1 - 3 * p2 + p3) * t3
        poly.append(tuple((0.5 * (a + b + c + d)) * W))

# rasterize silhouette mask
mask_img = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask_img).polygon(poly, fill=255)
mask_img = mask_img.filter(ImageFilter.GaussianBlur(1.5))
mask = np.asarray(mask_img, float) / 255.0

# ---------------------------------------------------------------- shading ---
ys, xs = np.mgrid[0:W, 0:W].astype(float)
nx, ny = xs / W, ys / W

# base tone + vertical gradient (bottom denser) + back-of-neck darkening
dens = 0.50 + 0.34 * ny + 0.18 * np.clip(nx - 0.5, 0, 1)

# form highlight: light grazes the upper crown -> thin the dots there
hl = np.exp(-(((nx - 0.55) ** 2) / 0.020 + ((ny - 0.31) ** 2) / 0.018))
dens -= 0.26 * hl
# secondary soft cheek light (kept well clear of the eye)
dens -= 0.12 * np.exp(-(((nx - 0.63) ** 2) / 0.016 + ((ny - 0.50) ** 2) / 0.020))

# rim shadow along the lower-right edge for volume
rim = np.exp(-(((nx - 0.70) ** 2) / 0.10 + ((ny - 0.66) ** 2) / 0.10))
dens += 0.20 * rim

def disc(cx, cy, r):
    return np.exp(-(((nx - cx) ** 2 + (ny - cy) ** 2) / (r * r)))

def add_streak(cx, cy, dx, dy, length, width, amp, n=60):
    """Feather striation: a soft dark curved stroke."""
    global dens
    for k in range(n):
        t = k / (n - 1)
        x = cx + dx * t + 0.04 * math.sin(t * 3.1)
        y = cy + dy * t
        dens += amp * disc(x, y, width) * (1 - 0.4 * t)

# neck feather striations (flow down-right)
for (cx, cy, dx, dy) in [
    (0.60, 0.58, 0.10, 0.26), (0.66, 0.55, 0.08, 0.30),
    (0.54, 0.64, 0.10, 0.22), (0.70, 0.50, 0.05, 0.30),
    (0.48, 0.70, 0.08, 0.16),
]:
    add_streak(cx, cy, dx, dy, 0.3, 0.018, 0.30)

# comb texture (denser, vivid feature)
dens += 0.22 * disc(0.55, 0.22, 0.16)
# wattle texture (denser)
dens += 0.26 * disc(0.345, 0.72, 0.075)
# throat under open beak
dens += 0.18 * disc(0.33, 0.55, 0.05)

# beak: keep both mandibles cleaner / lighter so the open scream reads
beak_zone = disc(0.225, 0.482, 0.075) + disc(0.262, 0.595, 0.055)
dens -= 0.20 * beak_zone
# open-mouth dark interior wedge (the scream)
dens += 0.34 * disc(0.330, 0.520, 0.034)
dens += 0.22 * disc(0.300, 0.520, 0.022)

# eye socket shadow + reserved highlight (white of eye) + pupil
dens += 0.42 * disc(0.402, 0.452, 0.052)       # socket shadow
eye_white = disc(0.398, 0.448, 0.024)
dens -= 1.00 * eye_white                          # reserve the eye
dens += 1.20 * disc(0.402, 0.452, 0.0095)         # pupil (dense)

dens = np.clip(dens, 0, 1) * mask

# ---------------------------------------------------------------- stipple ---
cx, cy, R = 0.5 * W, 0.5 * W, 0.470 * W
ringw = int(W * 0.012)

# RGBA artwork: transparent outside circle, white disc inside, navy stipple
canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
draw = ImageDraw.Draw(canvas)
draw.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(255, 255, 255, 255))

# jittered-grid blue-noise stipple, dot size follows local density
cell = 7.0
gx = int(W / cell)
for j in range(gx):
    for i in range(gx):
        px = int((i + 0.5) * cell)
        py = int((j + 0.5) * cell)
        if px >= W or py >= W:
            continue
        d = dens[py, px]
        if d <= 0.02:
            continue
        if random.random() > min(1.0, d * 1.3 + 0.05):
            continue
        jx = px + (random.random() - 0.5) * cell * 1.6
        jy = py + (random.random() - 0.5) * cell * 1.6
        if (jx - cx) ** 2 + (jy - cy) ** 2 > (R - 6) ** 2:
            continue
        r = (0.8 + 3.9 * d) * (0.85 + 0.3 * random.random())
        draw.ellipse([jx - r, jy - r, jx + r, jy + r], fill=INK + (255,))

draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=RING + (255,), width=ringw)
canvas = canvas.filter(ImageFilter.GaussianBlur(0.4))
art = canvas.resize((1024, 1024), Image.LANCZOS)   # master RGBA disc

# solid silhouette (for android monochrome): filled rooster + ring, navy on clear
mono = Image.new("RGBA", (W, W), (0, 0, 0, 0))
md = ImageDraw.Draw(mono)
md.polygon(poly, fill=INK + (255,))
md.ellipse([cx - R, cy - R, cx + R, cy + R], outline=INK + (255,), width=ringw)
mono = mono.filter(ImageFilter.GaussianBlur(0.5)).resize((512, 512), Image.LANCZOS)

# ---------------------------------------------------------------- export ---
def on_white(rgba, size):
    bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    out = Image.alpha_composite(bg, rgba).convert("RGB")
    return out.resize((size, size), Image.LANCZOS)

art.save("design/rooster_master_1024.png")                 # preview (transparent)
on_white(art, 1024).save("assets/icon.png")                # opaque square, white
on_white(art, 48).save("assets/favicon.png")               # browser tab
art.save("assets/splash-icon.png")                         # transparent -> white splash

# android adaptive foreground: disc scaled into safe zone on transparent 512
fg = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
inner = art.resize((round(512 * 0.82), round(512 * 0.82)), Image.LANCZOS)
off = (512 - inner.width) // 2
fg.paste(inner, (off, off), inner)
fg.save("assets/android-icon-foreground.png")

# android monochrome: same safe-zone scaling
mfg = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
minner = mono.resize((round(512 * 0.82), round(512 * 0.82)), Image.LANCZOS)
mfg.paste(minner, (off, off), minner)
mfg.save("assets/android-icon-monochrome.png")

print("exported icon, favicon, splash, android foreground + monochrome")
