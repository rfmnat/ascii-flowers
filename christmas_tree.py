"""
christmas_tree.py - a 3D ASCII Christmas tree.

A light spirals up from the snow and the tree grows behind it, written
as "merry christmas". The lights come on, the star lights up on top,
baubles and presents appear, and it snows. At the end the tree blows
away in a swirl of snow and it starts again.

Controls:
  mouse drag   rotate              mouse wheel  zoom
  UP / DOWN    tilt camera         L            next light pattern
  SPACE        pause               R            restart
  S            screenshot          ESC          quit

Requirements:  pip install pygame numpy
Export frames: python christmas_tree.py --export frames_dir [--fps 30] [--seconds 29]
"""
import math
import os
import sys

import numpy as np
import pygame

# ----------------------------------------------------------------- settings
W, H = 1100, 900
FONT_SIZE = 14
TEXT = "merry christmas "
RAMP = ".:-=+*#%@"
GROUND_CHARS = "..:*'"
SNOW_CHARS = "*.+'"
SPARK_CHARS = "*+.'"
BG = (3, 4, 10)
AUTO_SPIN = 0.30
CAM_DIST = 9.0
FOCAL = 1250.0
SCENE_LIFT = 2.15

LOOP = 29.0
T_COMET = (2.6, 8.6)          # comet climbs the tree
T_STAR = 8.7                  # star ignites
T_DISSOLVE = 22.5             # whirlwind starts
TREE_TOP = 4.0
STAR_Y = 4.22

GROUND, TRUNK, NEEDLE, LIGHT, ORN, STAR, PRESENT, SNOW, SPARK = range(1, 10)
EMISSIVE = (LIGHT, STAR, SPARK)

LIGHT_PAL = np.array([[1.00, 0.15, 0.10], [1.00, 0.75, 0.15], [0.20, 0.45, 1.00],
                      [0.20, 1.00, 0.55], [1.00, 0.25, 0.80], [1.00, 0.95, 0.85]])

CHARSET = "".join(sorted(set(TEXT + RAMP + GROUND_CHARS + SNOW_CHARS + SPARK_CHARS + "o@")))
CI = {c: i for i, c in enumerate(CHARSET)}
TEXT_IDX = np.array([CI[c] for c in TEXT])
RAMP_IDX = np.array([CI[c] for c in RAMP])
SPACE_IDX = CI[" "]

# six overlapping tiers: (y_bottom, y_top, bottom radius)
TIERS = []
for _i in range(6):
    _yb = 0.62 + _i * 0.52
    _h = 1.0 - _i * 0.03
    _rb = 1.78 * (1 - (_yb - 0.62) / 3.6) + 0.14
    TIERS.append((_yb, min(_yb + _h, TREE_TOP), _rb))


# ----------------------------------------------------------------- helpers
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease_out_cubic(k):
    return 1 - (1 - k) ** 3


def ease_out_back(k):
    c1 = 1.70158
    return 1 + (c1 + 1) * (k - 1) ** 3 + c1 * (k - 1) ** 2


def ease_out_bounce(k):
    n1, d1 = 7.5625, 2.75
    k = np.asarray(k, float)
    return np.where(k < 1 / d1, n1 * k * k,
           np.where(k < 2 / d1, n1 * (k - 1.5 / d1) ** 2 + 0.75,
           np.where(k < 2.5 / d1, n1 * (k - 2.25 / d1) ** 2 + 0.9375,
                    n1 * (k - 2.625 / d1) ** 2 + 0.984375)))


def normalize(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def comet_time(y):
    """When the comet passes height y."""
    return T_COMET[0] + np.clip((y - 0.6) / (TREE_TOP - 0.6), 0, 1) * (T_COMET[1] - T_COMET[0])


def tier_radius(y):
    """Outer radius of the foliage at height y (max over overlapping tiers)."""
    y = np.asarray(y, float)
    r = np.full(y.shape, 0.1)
    for yb, yt, rb in TIERS:
        v = np.clip((yt - y) / (yt - yb), 0, 1)
        inside = (y >= yb) & (y <= yt)
        r = np.where(inside, np.maximum(r, 0.1 + (rb - 0.1) * v ** 0.85), r)
    return r


def spiral(s, turns=5.5):
    y = 0.75 + s * (TREE_TOP - 0.85)
    th = s * 2 * np.pi * turns
    r = tier_radius(y) + 0.04
    return np.stack([r * np.cos(th), y, r * np.sin(th)], -1)


# ----------------------------------------------------------------- the tree
class Cloud:
    def __init__(self):
        self.parts = []

    def add(self, target, normal, mat, col, t0, start=None, glyph=None, delay=None, seq=None):
        n = len(target)
        self.parts.append(dict(
            target=target, normal=normal,
            start=target.copy() if start is None else start,
            mat=np.full(n, mat), col=col, t0=t0,
            glyph=np.full(n, -1) if glyph is None else glyph,
            delay=np.zeros(n) if delay is None else delay,
            seq=np.zeros(n) if seq is None else seq))

    def build(self):
        return {k: np.concatenate([p[k] for p in self.parts]) for k in self.parts[0]}


def tree_delay(y, rng, n):
    """Whirlwind order: bottom first, rising up into the star."""
    return (np.clip(y, 0, TREE_TOP) / TREE_TOP) * 1.6 + rng.random(n) * 0.5


def build_tree(seed=11):
    rng = np.random.default_rng(seed)
    cloud = Cloud()

    # ---- snowy ground: it snows into place ----------------------------
    n = 6500
    rr = np.sqrt(rng.random(n)) * 3.5
    th = rng.uniform(0, 2 * np.pi, n)
    x, z = rr * np.cos(th), rr * np.sin(th)
    y = 0.05 * np.sin(2.7 * x) * np.cos(2.1 * z) + 0.10 * np.exp(-(rr - 0.35) ** 2 / 0.25) + 0.03
    p = np.stack([x, y, z], 1)
    edge = np.clip(1.25 - rr / 3.5, 0.15, 1)[:, None]
    col = np.array([0.78, 0.86, 1.0]) * rng.uniform(0.55, 1.0, (n, 1)) * edge
    glyph = np.array([CI[c] for c in rng.choice(list(GROUND_CHARS), n)])
    cloud.add(p, np.tile([0, 1.0, 0], (n, 1)), GROUND, col, 0.1 + rng.random(n) * 2.2,
              start=p + np.stack([np.zeros(n), 5 + rng.random(n) * 2, np.zeros(n)], 1), glyph=glyph)

    # ---- trunk ---------------------------------------------------------
    n = 1500
    th = rng.uniform(0, 2 * np.pi, n)
    y = rng.uniform(0.0, 0.85, n)
    r = 0.2 * (1 + 0.07 * np.sin(th * 7 + y * 30))
    p = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
    col = np.array([0.62, 0.38, 0.20]) * rng.uniform(0.75, 1.1, (n, 1))
    cloud.add(p, np.stack([np.cos(th), np.zeros(n), np.sin(th)], 1), TRUNK, col,
              1.6 + y * 1.2, delay=tree_delay(y, rng, n))

    # ---- foliage tiers ---------------------------------------------------
    dark, light = np.array([0.06, 0.42, 0.14]), np.array([0.40, 1.0, 0.42])
    snow_white = np.array([0.88, 0.94, 1.0])
    for i, (yb, yt, rb) in enumerate(TIERS):
        h = yt - yb
        slant = math.hypot(h, rb)
        n = int(math.pi * (rb + 0.1) * slant * 900) + 400
        th = rng.uniform(0, 2 * np.pi, n)
        v = np.sqrt(rng.random(n))
        nb = int(8 + rb * 6)
        ridge = np.abs(np.cos(th * nb / 2)) ** 0.5
        r = (0.1 + (rb - 0.1) * v ** 0.85) * (1 - 0.24 * (1 - ridge) * v)
        y = yt - v * h - 0.10 * np.clip((v - 0.8) / 0.2, 0, 1) ** 2      # drooping tips
        # thicken the bottom edge so tiers read as layers
        fr = rng.random(n) < 0.18
        y = np.where(fr & (v > 0.75), y - rng.random(n) * 0.13, y)
        p = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
        slope = (rb - 0.1) / h
        nrm = normalize(np.stack([np.cos(th), np.full(n, slope * 0.8), np.sin(th)], 1))
        mix = np.clip(0.35 * v + 0.35 * ridge + 0.3 * rng.random(n), 0, 1)[:, None]
        col = dark + (light - dark) * mix
        # tucked under the tier above = shadowed, outer edge = lit: makes the layers read
        col *= (0.28 + 0.72 * v ** 0.9)[:, None]
        glyph = np.full(n, -1)
        snowy = (rng.random(n) < 0.11) & (v > 0.45)
        col[snowy] = snow_white * rng.uniform(0.8, 1.0, (snowy.sum(), 1))
        glyph[snowy] = CI["*"]
        t0 = comet_time(y) + 0.1 + rng.random(n) * 0.3
        start = np.stack([p[:, 0] * 0.08, y + 0.15, p[:, 2] * 0.08], 1)
        cloud.add(p, nrm, NEEDLE, col, t0, start=start, glyph=glyph, delay=tree_delay(y, rng, n))

    # ---- garland of lights spiralling up --------------------------------
    nb, per = 190, 10
    s = np.linspace(0.0, 1.0, nb)
    centres = spiral(s)
    idx = np.repeat(np.arange(nb), per)
    p = centres[idx] + rng.normal(size=(nb * per, 3)) * 0.04
    col = LIGHT_PAL[idx % len(LIGHT_PAL)]
    cloud.add(p, normalize(p * [1, 0, 1]), LIGHT, col, comet_time(p[:, 1]) + 0.5,
              delay=tree_delay(p[:, 1], rng, len(p)), seq=idx.astype(float))

    # ---- scattered warm fairy lights ------------------------------------
    nf, per = 120, 4
    ti = rng.choice(len(TIERS), nf, p=np.array([t[2] for t in TIERS]) / sum(t[2] for t in TIERS))
    th = rng.uniform(0, 2 * np.pi, nf)
    v = rng.uniform(0.35, 0.95, nf)
    yb, yt, rb = (np.array([TIERS[k][j] for k in ti]) for j in range(3))
    y = yt - v * (yt - yb)
    r = 0.1 + (rb - 0.1) * v ** 0.85 + 0.03
    c = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
    k = np.repeat(np.arange(nf), per)
    p = c[k] + rng.normal(size=(nf * per, 3)) * 0.02
    phase = rng.uniform(0, 6.28, nf)[k]
    cloud.add(p, normalize(p * [1, 0, 1]), LIGHT, np.tile([1.0, 0.85, 0.55], (len(p), 1)),
              comet_time(p[:, 1]) + 0.8 + rng.random(len(p)) * 0.4,
              delay=tree_delay(p[:, 1], rng, len(p)), seq=-1 - phase)

    # ---- baubles ----------------------------------------------------------
    orn_pal = np.array([[0.95, 0.12, 0.14], [1.0, 0.78, 0.22], [0.80, 0.84, 0.92],
                        [0.18, 0.38, 0.98], [0.78, 0.18, 0.75]])
    nbaub = 46
    ti = rng.choice(len(TIERS), nbaub, p=np.array([t[2] for t in TIERS]) / sum(t[2] for t in TIERS))
    for j in range(nbaub):
        yb, yt, rb = TIERS[ti[j]]
        th = rng.uniform(0, 2 * np.pi)
        v = rng.uniform(0.6, 0.95)
        y = yt - v * (yt - yb)
        r = 0.1 + (rb - 0.1) * v ** 0.85 + 0.1
        c = np.array([r * math.cos(th), y - 0.05, r * math.sin(th)])
        rad = rng.uniform(0.08, 0.12)
        m = 110
        d = normalize(rng.normal(size=(m, 3)))
        p = c + d * rad
        col = np.tile(orn_pal[j % len(orn_pal)], (m, 1))
        cloud.add(p, d, ORN, col, np.full(m, 9.2 + rng.random() * 2.0),
                  start=np.tile(c, (m, 1)), delay=tree_delay(np.full(m, y), rng, m))

    # ---- star (5 points, bevelled) ---------------------------------------
    R, r_in = 0.42, 0.18
    ang = np.pi / 2 + np.arange(10) * np.pi / 5
    rad = np.where(np.arange(10) % 2 == 0, R, r_in)
    poly = np.stack([rad * np.cos(ang), rad * np.sin(ang)], 1)
    m = 9000
    q = rng.uniform(-R, R, (m, 2))
    inside = np.zeros(m, bool)
    for a in range(10):
        (x1, y1), (x2, y2) = poly[a], poly[(a + 1) % 10]
        cross = ((y1 > q[:, 1]) != (y2 > q[:, 1])) & \
                (q[:, 0] < (x2 - x1) * (q[:, 1] - y1) / (y2 - y1 + 1e-12) + x1)
        inside ^= cross
    q = q[inside]
    m = len(q)
    rr = np.linalg.norm(q, axis=1)
    side = np.where(rng.random(m) < 0.5, -1.0, 1.0)
    zz = side * 0.07 * (1 - rr / R)
    p = np.stack([q[:, 0], q[:, 1] + STAR_Y, zz], 1)
    nrm = normalize(np.stack([q[:, 0] * 0.8, q[:, 1] * 0.8, side * 0.6], 1))
    col = np.array([1.0, 0.80, 0.28]) * (0.75 + 0.5 * (1 - rr / R))[:, None]
    cloud.add(p, nrm, STAR, col, np.full(m, T_STAR), start=np.tile([0, STAR_Y, 0], (m, 1)),
              delay=np.full(m, 2.3) + rng.random(m) * 0.3)

    # ---- presents (bounce in) ---------------------------------------------
    presents = [  # x, z, w, h, d, body, ribbon, rot
        (1.65, 0.90, 0.55, 0.40, 0.50, (0.85, 0.10, 0.12), (1.0, 0.80, 0.25), 0.3),
        (-1.75, 0.95, 0.46, 0.32, 0.46, (0.15, 0.35, 0.90), (0.95, 0.95, 1.0), -0.4),
        (0.35, 1.95, 0.40, 0.30, 0.40, (0.95, 0.75, 0.20), (0.85, 0.10, 0.12), 0.8),
        (-0.60, -1.90, 0.60, 0.45, 0.55, (0.10, 0.60, 0.30), (0.90, 0.12, 0.12), 0.1),
        (1.80, -1.20, 0.38, 0.55, 0.38, (0.60, 0.20, 0.75), (1.0, 0.80, 0.25), 0.5),
        (-1.45, -0.55, 0.32, 0.25, 0.32, (0.92, 0.92, 0.95), (0.85, 0.10, 0.12), 1.1),
    ]
    for j, (px, pz, w, hh, d, body, ribbon, rot) in enumerate(presents):
        faces = []
        dens = 2600
        for axis, sgn in [(0, 1), (0, -1), (1, 1), (2, 1), (2, -1)]:
            dims = np.array([w, hh, d])
            other = [a for a in range(3) if a != axis]
            m = int(dims[other[0]] * dims[other[1]] * dens) + 30
            lp = np.zeros((m, 3))
            lp[:, other[0]] = rng.uniform(-0.5, 0.5, m) * dims[other[0]]
            lp[:, other[1]] = rng.uniform(-0.5, 0.5, m) * dims[other[1]]
            lp[:, axis] = sgn * dims[axis] / 2
            nn = np.zeros((m, 3))
            nn[:, axis] = sgn
            faces.append((lp, nn))
        lp = np.concatenate([f[0] for f in faces])
        nn = np.concatenate([f[1] for f in faces])
        rib = (np.abs(lp[:, 0]) < 0.045) | (np.abs(lp[:, 2]) < 0.045)
        col = np.where(rib[:, None], ribbon, body) * rng.uniform(0.85, 1.05, (len(lp), 1))
        # bow on top
        m = 160
        bd = normalize(rng.normal(size=(m, 3)))
        bow = bd * [0.10, 0.06, 0.10] + [0, hh / 2 + 0.05, 0]
        lp = np.concatenate([lp, bow])
        nn = np.concatenate([nn, bd])
        col = np.concatenate([col, np.tile(ribbon, (m, 1))])
        c, s_ = math.cos(rot), math.sin(rot)
        rotm = np.array([[c, 0, -s_], [0, 1, 0], [s_, 0, c]])
        p = lp @ rotm.T + [px, hh / 2 + 0.05, pz]
        nn = nn @ rotm.T
        n = len(p)
        cloud.add(p, nn, PRESENT, col, np.full(n, 10.4 + j * 0.28), start=p + [0, 3.5, 0],
                  delay=0.3 + rng.random(n) * 0.6 + j * 0.1)

    return cloud.build()


# ----------------------------------------------------------------- renderer
class TreeScene:
    def __init__(self, font):
        self.font = font
        self.cw, self.ch = font.size("M")
        self.cols, self.rows = W // self.cw, H // self.ch
        self.cache = {}
        self.P = build_tree()
        self.zoom = 1.0
        self.pattern_shift = 0
        self.layer = pygame.Surface((W, H)).convert()

        mat = self.P["mat"]
        self.move_dur = np.select([mat == GROUND, mat == NEEDLE, mat == ORN, mat == STAR, mat == PRESENT],
                                  [1.4, 0.9, 0.55, 0.9, 1.1], 0.0)
        self.star_mask = mat == STAR

        rng = np.random.default_rng(5)
        # background stars on the character grid
        ns = 380
        self.sky = dict(c=rng.integers(0, self.cols, ns), r=rng.integers(0, self.rows, ns),
                        g=np.array([CI[c] for c in rng.choice(list(". .+*'"), ns)]),
                        b=rng.uniform(0.15, 0.55, ns), ph=rng.uniform(0, 6.28, ns),
                        sp=rng.uniform(0.5, 2.5, ns))
        # falling snow
        nsn = 900
        self.snow = dict(x=rng.uniform(-5, 5, nsn), z=rng.uniform(-5, 5, nsn), y=rng.uniform(0, 7.5, nsn),
                         sp=rng.uniform(0.35, 0.8, nsn), ph=rng.uniform(0, 6.28, nsn),
                         g=np.array([CI[c] for c in rng.choice(list(SNOW_CHARS), nsn)]))
        # spark bursts (star ignition and the finale)
        nb = 420
        self.burst = dict(dir=normalize(rng.normal(size=(nb, 3))) * rng.uniform(0.8, 3.6, (nb, 1)),
                          col=np.where(rng.random((nb, 1)) < 0.6, [1.0, 0.8, 0.3], [1.0, 1.0, 0.95]),
                          g=np.array([CI[c] for c in rng.choice(list(SPARK_CHARS), nb)]),
                          ph=rng.uniform(0, 6.28, nb))
        self.trail_jit = rng.normal(size=(160, 3)) * 0.05
        self.trail_g = np.array([CI[c] for c in rng.choice(list(SPARK_CHARS), 160)])

        self.star_glow = self.make_glow(150, 150, (1.0, 0.75, 0.30))
        self.rays = self.make_rays(260)
        self.base_glow = self.make_glow(380, 90, (0.35, 0.45, 0.85))
        self.comet_glow = self.make_glow(70, 70, (1.0, 0.9, 0.7))

    # ------------------------------------------------------------ sprites
    @staticmethod
    def make_glow(rx, ry, color):
        y, x = np.mgrid[-ry:ry, -rx:rx]
        d = np.sqrt((x / rx) ** 2 + (y / ry) ** 2)
        a = np.clip(1 - d, 0, 1) ** 2.2
        arr = (a[..., None] * np.array(color) * 255).astype(np.uint8)
        return pygame.surfarray.make_surface(arr.transpose(1, 0, 2)).convert()

    @staticmethod
    def make_rays(r):
        y, x = np.mgrid[-r:r, -r:r].astype(float)
        d = np.sqrt(x * x + y * y) / r
        ang = np.arctan2(y, x)
        long_rays = np.abs(np.cos(ang * 2)) ** 60          # 4 long rays
        short_rays = np.abs(np.cos(ang * 2 + np.pi / 2)) ** 60 * 0.55
        a = (long_rays * np.clip(1 - d, 0, 1) ** 1.5 + short_rays * np.clip(1 - d * 1.7, 0, 1) ** 1.5)
        arr = (a[..., None] * np.array([1.0, 0.85, 0.5]) * 255).clip(0, 255).astype(np.uint8)
        return pygame.surfarray.make_surface(arr.transpose(1, 0, 2)).convert()

    def glyph(self, key):
        s = self.cache.get(key)
        if s is None:
            ci, r, g, b = key >> 12, (key >> 8) & 15, (key >> 4) & 15, key & 15
            s = self.font.render(CHARSET[ci], True, (r * 17, g * 17, b * 17), (0, 0, 0)).convert()
            self.cache[key] = s
        return s

    # ------------------------------------------------------------ animation
    def light_state(self, t, seq, base_col):
        """Brightness, colour and glyph of each bulb for the current pattern."""
        garland = seq >= 0
        i = np.maximum(seq, 0)
        pattern = (int(t / 3.5) + self.pattern_shift) % 4 if t > 12 else 0
        if pattern == 0:      # chase
            b = 0.2 + 0.8 * (0.5 + 0.5 * np.sin(t * 4.5 - i * 0.45)) ** 4
            col = base_col
        elif pattern == 1:    # alternate blink
            b = np.where((i.astype(int) + int(t * 2.5)) % 2 == 0, 1.0, 0.18)
            col = base_col
        elif pattern == 2:    # rainbow wave
            b = np.ones_like(i)
            col = LIGHT_PAL[(i.astype(int) + int(t * 8)) % len(LIGHT_PAL)]
        else:                 # sparkle
            b = 0.25 + 0.75 * (np.sin(t * 7 + i * 2.39) > 0.55)
            col = base_col
        ph = -1 - seq
        fairy_b = 0.25 + 0.75 * np.maximum(0, np.sin(t * (1.5 + ph * 0.3) + ph * 7)) ** 3
        b = np.where(garland, b, fairy_b)
        col = np.where(garland[:, None], col, base_col)
        g = np.where(garland, np.where(b > 0.6, CI["@"], CI["o"]), np.where(fairy_b > 0.6, CI["*"], CI["+"]))
        return b, col, g

    def points_at(self, t):
        P = self.P
        mat = P["mat"]
        dur = self.move_dur
        k = np.where(dur > 0, np.clip((t - P["t0"]) / np.maximum(dur, 1e-6), 0, 1), (t >= P["t0"]) * 1.0)
        e = np.select([mat == PRESENT, (mat == NEEDLE) | (mat == ORN) | (mat == STAR)],
                      [ease_out_bounce(k), ease_out_back(k)], ease_out_cubic(k))
        pos = P["start"] + (P["target"] - P["start"]) * e[:, None]
        normal = P["normal"].copy()
        vis = np.clip((t - P["t0"]) / 0.25, 0, 1)
        col = P["col"].copy()
        glyph = P["glyph"].copy()

        # spinning star
        sm = self.star_mask
        a = t * 1.4
        ca, sa = math.cos(a), math.sin(a)
        local = pos[sm] - [0, STAR_Y, 0]
        pos[sm] = np.stack([local[:, 0] * ca - local[:, 2] * sa, local[:, 1],
                            local[:, 0] * sa + local[:, 2] * ca], 1) + [0, STAR_Y, 0]
        nl = normal[sm]
        normal[sm] = np.stack([nl[:, 0] * ca - nl[:, 2] * sa, nl[:, 1], nl[:, 0] * sa + nl[:, 2] * ca], 1)
        col[sm] *= 0.85 + 0.15 * math.sin(t * 6)

        # lights
        lm = mat == LIGHT
        b, lc, lg = self.light_state(t, P["seq"][lm], col[lm])
        col[lm] = lc * b[:, None]
        glyph[lm] = lg

        # growth flash
        age = np.maximum(t - P["t0"], 0)
        flash = np.where(t >= P["t0"], np.exp(-age * 4.0), 0) * np.isin(mat, (NEEDLE, LIGHT, ORN, STAR)) * 0.7

        # finale: whirlwind of snow rising into the sky
        f = np.clip((t - T_DISSOLVE - P["delay"]) / 2.2, 0, 1) * (mat != GROUND)
        if f.max() > 0:
            r = np.hypot(pos[:, 0], pos[:, 2])
            th = np.arctan2(pos[:, 2], pos[:, 0]) + f ** 2 * 5 + f * 1.5
            r = r * (1 + f * 1.8) + f * 0.4
            pos = np.stack([r * np.cos(th), pos[:, 1] + f ** 2 * 3.5 + f * 0.4, r * np.sin(th)], 1)
            col = col + (np.array([0.85, 0.92, 1.0]) - col) * f[:, None]
            vis = vis * (1 - f ** 1.5)
        vis = np.where(mat == GROUND, vis * (1 - smoothstep(T_DISSOLVE + 2.0, T_DISSOLVE + 4.5, t)), vis)

        extra = []
        # comet climbing the spiral
        if T_COMET[0] - 0.3 <= t <= T_COMET[1] + 0.4:
            sh = np.clip((t - T_COMET[0]) / (T_COMET[1] - T_COMET[0]), 0, 1)
            s = sh - np.linspace(0, 0.075, 160)
            tp = spiral(np.clip(s, 0, 1)) * [1.12, 1, 1.12] + self.trail_jit * np.linspace(0.2, 1.5, 160)[:, None]
            tv = np.linspace(1, 0, 160) ** 1.5 * (s >= 0) * (1 - smoothstep(T_COMET[1], T_COMET[1] + 0.4, t))
            tc = np.array([1.0, 0.92, 0.7]) * (0.6 + 0.4 * np.linspace(1, 0, 160))[:, None]
            g = self.trail_g.copy()
            g[:6] = CI["@"]
            extra.append((tp, tc, g, tv, SPARK))
            self.comet_pos = tp[0]
        else:
            self.comet_pos = None

        # spark bursts
        for tb, centre in ((T_STAR, (0, STAR_Y, 0)), (T_DISSOLVE + 2.6, (0, STAR_Y + 3.2, 0))):
            kb = t - tb
            if 0 <= kb <= 2.8:
                B = self.burst
                bp = np.array(centre) + B["dir"] * (1 - math.exp(-kb * 2.5)) / 2.5 * 2.2 + [0, -0.35 * kb * kb, 0]
                bv = np.full(len(bp), (1 - kb / 2.8) ** 1.3) * (0.5 + 0.5 * (np.sin(t * 20 + B["ph"]) > -0.3))
                extra.append((bp, B["col"], B["g"], bv, SPARK))

        # falling snow (all the time)
        S = self.snow
        sy = np.mod(S["y"] - t * S["sp"], 7.5)
        sp = np.stack([S["x"] + 0.25 * np.sin(t * 0.8 + S["ph"]), sy, S["z"] + 0.2 * np.cos(t * 0.6 + S["ph"])], 1)
        sv = np.clip(sy / 0.4, 0, 1) * np.clip((7.5 - sy) / 0.8, 0, 1)
        extra.append((sp, np.tile([0.8, 0.87, 1.0], (len(sp), 1)), S["g"], sv, SNOW))

        if extra:
            ne = sum(len(x[0]) for x in extra)
            pos = np.concatenate([pos] + [x[0] for x in extra])
            col = np.concatenate([col] + [x[1] for x in extra])
            glyph = np.concatenate([glyph] + [x[2] for x in extra])
            vis = np.concatenate([vis] + [x[3] for x in extra])
            mat = np.concatenate([mat] + [np.full(len(x[0]), x[4]) for x in extra])
            flash = np.concatenate([flash, np.zeros(ne)])
            normal = np.concatenate([normal, np.tile([0, 0, -1.0], (ne, 1))])
        return pos, normal, col, glyph, vis, flash, mat

    def rotate(self, v, yaw, pitch):
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x, y, z = v[:, 0], v[:, 1], v[:, 2]
        xr = x * cy - z * sy
        zr = x * sy + z * cy
        return np.stack([xr, y * cp + zr * sp, -y * sp + zr * cp], 1)

    def project(self, pos, yaw, pitch):
        v = self.rotate(pos - [0, SCENE_LIFT, 0], yaw, pitch)
        zc = v[:, 2] + CAM_DIST
        f = FOCAL * self.zoom
        return W / 2 + v[:, 0] * f / zc, H * 0.5 - v[:, 1] * f / zc, zc

    def render(self, screen, t, yaw, pitch):
        pos, normal, col, glyph, vis, flash, mat = self.points_at(t)
        m = vis > 0.04
        pos, normal, col, glyph, vis, flash, mat = pos[m], normal[m], col[m], glyph[m], vis[m], flash[m], mat[m]

        sx, sy, zc = self.project(pos, yaw, pitch)
        c = np.floor(sx / self.cw).astype(int)
        r = np.floor(sy / self.ch).astype(int)
        ok = (c >= 0) & (c < self.cols) & (r >= 0) & (r < self.rows) & (zc > 0.5)
        idx = np.where(ok)[0]
        c, r, zc = c[ok], r[ok], zc[ok]

        key = r * self.cols + c
        order = np.lexsort((zc, key))
        _, first = np.unique(key[order], return_index=True)
        pick = order[first]
        sel = idx[pick]
        c, r, zc = c[pick], r[pick], zc[pick]

        L = normalize(np.array([-0.5, 0.8, -0.6]))
        Hv = normalize(L + np.array([0, 0, -1.0]))
        n = self.rotate(normal[sel], yaw, pitch)
        lam = np.clip(n @ L, 0, 1)
        m_ = mat[sel]
        emissive = np.isin(m_, EMISSIVE)
        fog = np.clip(1.15 - (zc - (CAM_DIST - 3)) / 9, 0.35, 1)
        shade = np.select([m_ == GROUND, m_ == SNOW, emissive], [np.ones_like(lam), np.ones_like(lam), np.ones_like(lam)],
                          0.25 + 0.75 * lam)
        rgb = col[sel] * (shade * np.where(emissive, np.maximum(fog, 0.75), fog) * vis[sel])[:, None]
        spec = np.clip(n @ Hv, 0, 1) ** 24 * np.select([m_ == ORN, m_ == PRESENT], [1.0, 0.4], 0.0)
        rgb = rgb + (spec * vis[sel])[:, None] * 0.9 + flash[sel][:, None] * np.array([1.0, 0.95, 0.8])
        q = np.clip(rgb * 15 + 0.5, 0, 15).astype(int)

        g = glyph[sel].copy()
        need = g < 0
        leaf = need & (m_ == NEEDLE)
        g[leaf] = TEXT_IDX[(c[leaf] + r[leaf] * 3) % len(TEXT)]
        ramp = need & ~leaf
        g[ramp] = RAMP_IDX[np.clip((lam[ramp] * 0.85 + 0.15) * (len(RAMP) - 1), 0, len(RAMP) - 1).astype(int)]

        keys = (g << 12) | (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]
        draw = (g != SPACE_IDX) & (q.sum(1) > 0)

        # background stars (drawn first, tree cells overwrite them)
        K = self.sky
        sb = K["b"] * (0.55 + 0.45 * np.sin(t * K["sp"] + K["ph"]))
        sq = np.clip(sb[:, None] * np.array([0.85, 0.9, 1.0]) * 15 + 0.5, 0, 15).astype(int)
        skeys = (K["g"] << 12) | (sq[:, 0] << 8) | (sq[:, 1] << 4) | sq[:, 2]
        sdraw = K["g"] != SPACE_IDX

        all_keys = np.concatenate([skeys[sdraw], keys[draw]]).tolist()
        xs = np.concatenate([K["c"][sdraw], c[draw]]) * self.cw
        ys = np.concatenate([K["r"][sdraw], r[draw]]) * self.ch

        self.layer.fill((0, 0, 0))
        gl = self.glyph
        self.layer.blits([(gl(k_), (x, y)) for k_, x, y in zip(all_keys, xs.tolist(), ys.tolist())], doreturn=False)

        # compose
        screen.fill(BG)
        bx, by, _ = self.project(np.array([[0, -0.1, 0]]), yaw, pitch)
        ground_k = smoothstep(0.5, 3.0, t) * (1 - smoothstep(T_DISSOLVE + 2, T_DISSOLVE + 4.5, t)) * 0.22
        self.blit_glow(screen, self.base_glow, bx[0], by[0], ground_k)

        screen.blit(self.layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        small = pygame.transform.smoothscale(self.layer, (W // 5, H // 5))
        small = pygame.transform.smoothscale(small, (W // 10, H // 10))
        bloom = pygame.transform.smoothscale(small, (W, H))
        screen.blit(bloom, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(bloom, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        # star glow + rotating rays
        star_k = smoothstep(T_STAR - 0.1, T_STAR + 0.4, t) * (1 - smoothstep(T_DISSOLVE + 2.0, T_DISSOLVE + 3.0, t))
        if star_k > 0.01:
            stx, sty, _ = self.project(np.array([[0, STAR_Y, 0]]), yaw, pitch)
            ignite = 1 + 1.5 * math.exp(-max(t - T_STAR, 0) * 2.5)
            pulse = 0.85 + 0.15 * math.sin(t * 3)
            self.blit_glow(screen, self.star_glow, stx[0], sty[0], star_k * pulse * ignite)
            rays = pygame.transform.rotozoom(self.rays, t * 12 % 90, 0.8 + 0.2 * math.sin(t * 2.2) + 0.6 * (ignite - 1))
            self.blit_glow(screen, rays, stx[0], sty[0], star_k * pulse)
        if self.comet_pos is not None:
            cx, cy, _ = self.project(self.comet_pos[None], yaw, pitch)
            self.blit_glow(screen, self.comet_glow, cx[0], cy[0], 1.0)

    @staticmethod
    def blit_glow(screen, sprite, x, y, k):
        if k <= 0.01:
            return
        s = sprite.copy()
        v = int(min(k, 1.0) * 255)
        s.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        pos = (x - s.get_width() / 2, y - s.get_height() / 2)
        screen.blit(s, pos, special_flags=pygame.BLEND_RGB_ADD)
        if k > 1.0:
            s2 = sprite.copy()
            v = int(min(k - 1.0, 1.0) * 255)
            s2.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            screen.blit(s2, pos, special_flags=pygame.BLEND_RGB_ADD)


# ----------------------------------------------------------------- main
def get_font():
    for name in ("consolas", "cascadiamono", "menlo", "dejavusansmono", "couriernew", "monospace"):
        path = pygame.font.match_font(name)
        if path:
            return pygame.font.Font(path, FONT_SIZE)
    return pygame.font.SysFont(None, FONT_SIZE)


def export(out_dir, fps, seconds):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    scene = TreeScene(get_font())
    os.makedirs(out_dir, exist_ok=True)
    for i in range(int(fps * seconds)):
        t = i / fps
        scene.render(screen, t % LOOP, 0.4 + t * AUTO_SPIN, 0.22)
        pygame.image.save(screen, os.path.join(out_dir, f"frame_{i:05d}.png"))
    pygame.quit()


def main():
    if "--export" in sys.argv:
        a = sys.argv
        out = a[a.index("--export") + 1]
        fps = int(a[a.index("--fps") + 1]) if "--fps" in a else 30
        secs = float(a[a.index("--seconds") + 1]) if "--seconds" in a else LOOP
        export(out, fps, secs)
        return

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("christmas_tree.py")
    scene = TreeScene(get_font())
    clock = pygame.time.Clock()

    t, yaw, pitch = 0.0, 0.4, 0.22
    paused, dragging = False, False
    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_SPACE:
                    paused = not paused
                elif e.key == pygame.K_r:
                    t = 0.0
                elif e.key == pygame.K_l:
                    scene.pattern_shift += 1
                elif e.key == pygame.K_s:
                    pygame.image.save(screen, f"christmas_tree_{int(t * 100):05d}.png")
            if e.type == pygame.MOUSEWHEEL:
                scene.zoom = max(0.5, min(2.0, scene.zoom * (1.1 ** e.y)))
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                dragging = True
            if e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                dragging = False
            if e.type == pygame.MOUSEMOTION and dragging:
                yaw += e.rel[0] * 0.01
                pitch = max(-0.2, min(0.9, pitch + e.rel[1] * 0.005))
        keys = pygame.key.get_pressed()
        if keys[pygame.K_UP]:
            pitch = min(0.9, pitch + dt)
        if keys[pygame.K_DOWN]:
            pitch = max(-0.2, pitch - dt)

        if not paused:
            t = (t + dt) % LOOP
            if not dragging:
                yaw += AUTO_SPIN * dt

        scene.render(screen, t, yaw, pitch)
        pygame.display.flip()


if __name__ == "__main__":
    main()
