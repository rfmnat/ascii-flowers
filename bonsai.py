"""
bonsai.py - a 3D ASCII bonsai that grows from a seed of light.

The tree is a 3D point cloud (pot, pebbles, S-curved trunk, branches and
cloud-like foliage pads). Every frame it is rotated, projected and z-buffered
onto a character grid, so the canopy reads as rows of "bonsai bonsai ...".

Timeline (loops every ~26s):
  seed glow -> sparks spiral in -> pot forms, pebbles rain in -> trunk grows
  -> branches -> foliage pads bloom -> hold + falling leaves -> autumn
  -> blows away in the wind -> repeat

Controls:
  mouse drag   rotate            UP / DOWN   tilt camera
  SPACE        pause             R           restart
  S            screenshot        ESC         quit

Requirements:  pip install pygame numpy
Export frames: python bonsai.py --export frames_dir [--fps 30] [--seconds 26]
"""
import math
import os
import sys

import numpy as np
import pygame

# ----------------------------------------------------------------- settings
W, H = 1100, 900
FONT_SIZE = 14
TEXT = "bonsai "
RAMP = ".:-=+*#%@"           # brightness ramp for wood and pot
PEBBLE_CHARS = "o0O@."
SPARK_CHARS = "*+.'"
FALL_CHARS = ",'`*"
BG = (6, 5, 9)
AUTO_SPIN = 0.32             # rad / s
CAM_DIST = 8.5
FOCAL = 1500.0
SCENE_LIFT = 1.55            # world y that sits at the screen centre

LOOP = 26.0
T_AUTUMN = (18.0, 20.5)
T_DISSOLVE = 21.5
T_FALL_START = 12.0

POT, PEBBLE, WOOD, LEAF, GROUND = 1, 2, 3, 4, 5
MOVE_DUR = {POT: 1.2, PEBBLE: 0.9, WOOD: 0.0, LEAF: 0.8, GROUND: 0.8}

CHARSET = "".join(sorted(set(TEXT + RAMP + PEBBLE_CHARS + SPARK_CHARS + FALL_CHARS)))
CI = {c: i for i, c in enumerate(CHARSET)}
TEXT_IDX = np.array([CI[c] for c in TEXT])
RAMP_IDX = np.array([CI[c] for c in RAMP])
SPACE_IDX = CI[" "]


# ----------------------------------------------------------------- helpers
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ease_out_cubic(k):
    return 1 - (1 - k) ** 3


def ease_out_back(k):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (k - 1) ** 3 + c1 * (k - 1) ** 2


def normalize(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def catmull(pts, n=30):
    pts = np.asarray(pts, float)
    P = np.vstack([pts[0] * 2 - pts[1], pts, pts[-1] * 2 - pts[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t
                              + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return np.array(out)


def curve_at(curve, u):
    seg = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    s /= s[-1]
    return np.stack([np.interp(u, s, curve[:, i]) for i in range(3)], -1), s


# ----------------------------------------------------------------- the tree
class Cloud:
    """Accumulates points with all the per-point attributes the animation needs."""

    def __init__(self):
        self.parts = []

    def add(self, target, normal, mat, col_a, t0, start=None, col_b=None,
            glyph=None, delay=None, drift=None):
        n = len(target)
        self.parts.append(dict(
            target=target, normal=normal,
            start=target.copy() if start is None else start,
            mat=np.full(n, mat), col_a=col_a,
            col_b=col_a.copy() if col_b is None else col_b,
            t0=t0, glyph=np.full(n, -1) if glyph is None else glyph,
            delay=np.zeros(n) if delay is None else delay,
            drift=np.zeros((n, 3)) if drift is None else drift))

    def build(self):
        return {k: np.concatenate([p[k] for p in self.parts]) for k in self.parts[0]}


def build_bonsai(seed=7):
    rng = np.random.default_rng(seed)
    cloud = Cloud()

    # ---- ground dots (the dim floor in the reference) -----------------
    n = 2600
    r = np.sqrt(rng.uniform(1.9 ** 2, 4.2 ** 2, n))
    a = rng.uniform(0, 2 * np.pi, n)
    p = np.stack([r * np.cos(a), np.zeros(n), r * np.sin(a) * 0.8], 1)
    fade = np.clip(1.25 - r / 4.2, 0.15, 1)[:, None]
    cloud.add(p, np.tile([0, 1, 0], (n, 1)), GROUND,
              np.array([0.38, 0.17, 0.10]) * fade, 0.4 + r * 0.25 + rng.random(n) * 0.3,
              start=p + [0, -0.4, 0], glyph=np.full(n, CI["."]),
              delay=0.5 + rng.random(n) * 2.0)

    # ---- pot: shallow oval bowl ---------------------------------------
    RX, RZ, TOP = 1.55, 0.95, 0.42
    n = 9500
    th = rng.uniform(0, 2 * np.pi, n)
    v = rng.random(n)
    s = 0.84 + 0.16 * np.sin(v * np.pi / 2)
    y = 0.06 + (TOP - 0.06) * v
    p = np.stack([RX * s * np.cos(th), y, RZ * s * np.sin(th)], 1)
    nrm = normalize(np.stack([np.cos(th) / RX, -0.25 + 0 * th, np.sin(th) / RZ], 1))
    shade = np.where(np.abs(y - 0.13) < 0.025, 0.6, 1.0)       # decorative line
    col = np.array([0.50, 0.42, 0.38]) * shade[:, None]
    t0 = 1.5 + (th / (2 * np.pi)) * 1.4 + rng.random(n) * 0.25
    start = p + normalize(rng.normal(size=(n, 3))) * 2.8 + [0, 1.2, 0]
    cloud.add(p, nrm, POT, col, t0, start=start,
              delay=1.6 + rng.random(n) * 1.4, drift=rng.normal(size=(n, 3)) * 0.25 + [0, -0.4, 0])

    # rim
    n = 2900
    th = rng.uniform(0, 2 * np.pi, n)
    rr = rng.uniform(0.93, 1.0, n)
    p = np.stack([RX * rr * np.cos(th), np.full(n, TOP + 0.02), RZ * rr * np.sin(th)], 1)
    cloud.add(p, np.tile([0, 1, 0], (n, 1)), POT, np.tile([0.58, 0.49, 0.44], (n, 1)),
              1.5 + (th / (2 * np.pi)) * 1.4 + 0.2, start=p + [0, 2.5, 0],
              delay=1.6 + rng.random(n) * 1.4)

    # feet
    for fx, fz in [(-1.0, -0.55), (1.0, -0.55), (-1.0, 0.55), (1.0, 0.55)]:
        n = 220
        p = np.stack([fx + rng.uniform(-0.14, 0.14, n), rng.uniform(0, 0.06, n),
                      fz + rng.uniform(-0.1, 0.1, n)], 1)
        cloud.add(p, np.tile([0, -0.3, -1.0], (n, 1)), POT, np.tile([0.40, 0.33, 0.30], (n, 1)),
                  np.full(n, 2.8), start=p + [0, -0.5, 0], delay=1.6 + rng.random(n))

    # pebbles: rain into the pot
    n = 6500
    rr = np.sqrt(rng.random(n)) * 0.93
    th = rng.uniform(0, 2 * np.pi, n)
    px, pz = RX * rr * np.cos(th), RZ * rr * np.sin(th)
    keep = (px - 0.15) ** 2 + pz ** 2 > 0.22 ** 2                  # trunk hole
    px, pz, rr = px[keep], pz[keep], rr[keep]
    n = len(px)
    p = np.stack([px, TOP + 0.02 + 0.06 * (1 - rr) + rng.random(n) * 0.03, pz], 1)
    palette = np.array([[0.82, 0.64, 0.36], [0.58, 0.55, 0.50], [0.30, 0.32, 0.36],
                        [0.90, 0.80, 0.60], [0.55, 0.40, 0.22], [0.40, 0.45, 0.42]])
    col = palette[rng.integers(0, len(palette), n)] * rng.uniform(0.75, 1.1, (n, 1))
    glyph = np.array([CI[c] for c in rng.choice(list(PEBBLE_CHARS), n)])
    cloud.add(p, normalize(np.tile([0, 1, -0.4], (n, 1))), PEBBLE, col,
              3.0 + rng.random(n) * 1.3, start=p + np.stack([np.zeros(n), 2 + rng.random(n) * 2, np.zeros(n)], 1),
              glyph=glyph, delay=1.4 + rng.random(n) * 1.5,
              drift=rng.normal(size=(n, 3)) * 0.2 + [0, -0.3, 0])

    # ---- trunk & branches ----------------------------------------------
    wood_col = np.array([0.85, 0.55, 0.32])

    def tube(path, r0, r1, t_start, t_dur, density=1400):
        curve = catmull(path, 30)
        length = np.linalg.norm(np.diff(curve, axis=0), axis=1).sum()
        n = int(length * 2 * np.pi * (r0 + r1) / 2 * density) + 60
        u = rng.random(n)
        c, _ = curve_at(curve, u)
        c2, _ = curve_at(curve, np.clip(u + 0.003, 0, 1))
        c1, _ = curve_at(curve, np.clip(u - 0.003, 0, 1))
        T = normalize(c2 - c1)
        ref = np.where(np.abs(T[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])
        n1 = normalize(np.cross(T, ref))
        n2 = np.cross(T, n1)
        th = rng.uniform(0, 2 * np.pi, n)
        rad = (r0 + (r1 - r0) * u) * (1 + 0.08 * np.sin(th * 6 + u * 45))
        d = np.cos(th)[:, None] * n1 + np.sin(th)[:, None] * n2
        pos = c + d * rad[:, None]
        bark = 0.8 + 0.35 * (0.5 + 0.5 * np.sin(th * 6 + u * 45))
        col = wood_col * bark[:, None] * rng.uniform(0.85, 1.1, (n, 1))
        cloud.add(pos, d, WOOD, col, t_start + u * t_dur,
                  delay=1.2 + (1 - u) * 0.9 + rng.random(n) * 0.4,
                  drift=rng.normal(size=(n, 3)) * 0.2 + [0, -0.5, 0])
        return curve

    trunk = tube([(0.15, 0.30, 0.0), (0.05, 0.70, 0.05), (-0.20, 1.05, 0.05),
                  (-0.05, 1.38, 0.0), (0.22, 1.68, -0.05), (0.12, 2.05, 0.0),
                  (0.00, 2.48, 0.05)], 0.21, 0.08, 3.5, 3.6)

    def on(curve, u):
        return tuple(curve_at(curve, np.array([u]))[0][0])

    left = tube([on(trunk, 0.48), (-0.60, 1.42, 0.15), (-1.20, 1.50, 0.20),
                 (-1.75, 1.47, 0.10), (-2.25, 1.62, 0.0)], 0.11, 0.035, 5.8, 2.6)
    right = tube([on(trunk, 0.60), (0.70, 1.78, -0.10), (1.30, 1.74, 0.0),
                  (1.90, 1.62, 0.05), (2.30, 1.36, 0.10), (2.45, 1.02, 0.15)], 0.11, 0.035, 6.2, 2.9)
    tube([on(trunk, 1.0), (-0.45, 2.62, 0.10), (-0.95, 2.62, 0.20)], 0.07, 0.03, 7.0, 1.3)
    tube([on(trunk, 0.95), (0.50, 2.66, -0.10), (1.05, 2.58, 0.0)], 0.07, 0.03, 7.0, 1.3)
    tube([on(trunk, 0.85), (-0.30, 2.30, -0.30), (-0.65, 2.40, -0.45)], 0.05, 0.025, 6.9, 1.0)
    tube([on(left, 0.55), (-1.35, 1.75, -0.20), (-1.45, 1.92, -0.25)], 0.045, 0.025, 7.3, 0.9)
    tube([on(right, 0.45), (1.55, 1.95, 0.15), (1.70, 2.10, 0.20)], 0.045, 0.025, 7.6, 0.9)

    # ---- foliage pads (lumpy cloud shapes) -------------------------------
    pads = [  # centre, radii, start time
        ((0.05, 2.78, 0.00), (1.35, 0.50, 1.00), 8.0),
        ((-0.80, 2.25, 0.30), (0.65, 0.35, 0.50), 8.4),
        ((-1.95, 1.80, 0.05), (0.95, 0.42, 0.75), 8.7),
        ((1.60, 1.98, -0.05), (0.95, 0.50, 0.80), 9.1),
        ((2.40, 1.30, 0.10), (0.55, 0.45, 0.50), 9.8),
    ]
    green_dark, green_light = np.array([0.12, 0.42, 0.12]), np.array([0.62, 0.95, 0.30])
    aut_dark, aut_light = np.array([0.62, 0.14, 0.05]), np.array([1.00, 0.70, 0.18])
    wind = np.array([1.6, 0.7, 0.3])

    for (c, r, ts) in pads:
        c, r = np.array(c), np.array(r)
        k = int(9 * r[0] * r[2]) + 4
        u = normalize(rng.normal(size=(k, 3))) * rng.random((k, 1)) ** 0.5
        centres = c + u * r * [0.75, 0.45, 0.75]
        br = rng.uniform(0.30, 0.46, k) * (0.6 + 0.4 * r.mean() / 0.8)
        radii = np.stack([br, br * 0.68, br], 1)
        pts, nrms = [], []
        for i in range(k):
            m = int(4 * np.pi * br[i] ** 2 * 950)
            d = normalize(rng.normal(size=(m, 3)))
            d[:, 1] = np.where(d[:, 1] < 0, d[:, 1] * 0.75, d[:, 1])   # flatter underside
            p = centres[i] + d * radii[i]
            inside = np.zeros(m, bool)
            for j in range(k):
                if j != i:
                    q = (p - centres[j]) / (radii[j] * 0.97)
                    inside |= (q ** 2).sum(1) < 1
            pts.append(p[~inside])
            nrms.append(normalize(d[~inside] / radii[i]))
        # a few interior points so gaps show depth instead of void
        m = int(k * 110)
        inner = c + normalize(rng.normal(size=(m, 3))) * rng.random((m, 1)) ** 0.5 * r * 0.7
        pts.append(inner)
        nrms.append(normalize(inner - c))
        p = np.concatenate(pts)
        nrm = np.concatenate(nrms)
        n = len(p)

        h = np.clip((p[:, 1] - (c[1] - r[1])) / (2 * r[1]), 0, 1)
        mix = np.clip(h * 0.7 + rng.random(n) * 0.35, 0, 1)[:, None]
        col_a = green_dark + (green_light - green_dark) * mix
        col_b = aut_dark + (aut_light - aut_dark) * mix
        dist = np.linalg.norm((p - c) / r, axis=1)
        t0 = ts + dist * 2.2 + rng.random(n) * 0.6
        start = c + (p - c) * 0.15 - [0, 0.15, 0]
        cloud.add(p, nrm, LEAF, col_a, t0, start=start, col_b=col_b,
                  delay=rng.random(n) * 1.4 + (1 - h) * 0.4,
                  drift=wind + rng.normal(size=(n, 3)) * 0.6)

    return cloud.build()


# ----------------------------------------------------------------- renderer
class BonsaiScene:
    def __init__(self, font):
        self.font = font
        self.cw, self.ch = font.size("M")
        self.cols, self.rows = W // self.cw, H // self.ch
        self.cache = {}
        self.P = build_bonsai()
        self.leaf_idx = np.where(self.P["mat"] == LEAF)[0]
        self.layer = pygame.Surface((W, H)).convert()
        self.glow = self.make_glow(260, 120, (1.0, 0.38, 0.12))
        self.core = self.make_glow(60, 60, (1.0, 0.85, 0.55))

        rng = np.random.default_rng(3)
        self.n_spark = 600
        self.spark = dict(r0=rng.uniform(1.2, 4.5, self.n_spark), a0=rng.uniform(0, 2 * np.pi, self.n_spark),
                          h0=rng.uniform(-0.5, 4.5, self.n_spark), dur=rng.uniform(1.6, 3.0, self.n_spark),
                          off=rng.uniform(0, 0.8, self.n_spark),
                          glyph=np.array([CI[c] for c in rng.choice(list(SPARK_CHARS), self.n_spark)]))
        self.n_fall = 260
        self.fall = dict(off=rng.uniform(0, 4.0, self.n_fall), life=rng.uniform(3.0, 5.0, self.n_fall),
                         phase=rng.uniform(0, 2 * np.pi, self.n_fall),
                         glyph=np.array([CI[c] for c in rng.choice(list(FALL_CHARS), self.n_fall)]))

    @staticmethod
    def make_glow(rx, ry, color):
        y, x = np.mgrid[-ry:ry, -rx:rx]
        d = np.sqrt((x / rx) ** 2 + (y / ry) ** 2)
        a = np.clip(1 - d, 0, 1) ** 2.2
        arr = (a[..., None] * np.array(color) * 255).astype(np.uint8)
        surf = pygame.surfarray.make_surface(arr.transpose(1, 0, 2))
        return surf.convert()

    def glyph(self, key):
        s = self.cache.get(key)
        if s is None:
            ci, r, g, b = key >> 12, (key >> 8) & 15, (key >> 4) & 15, key & 15
            s = self.font.render(CHARSET[ci], True, (r * 17, g * 17, b * 17), (0, 0, 0)).convert()
            self.cache[key] = s
        return s

    # -------------------------------------------------------------- frame
    def points_at(self, t):
        P = self.P
        mat = P["mat"]
        dur = np.vectorize(MOVE_DUR.get)(mat) if not hasattr(self, "_dur") else self._dur
        self._dur = dur
        k = np.where(dur > 0, np.clip((t - P["t0"]) / np.maximum(dur, 1e-6), 0, 1), (t >= P["t0"]) * 1.0)
        e = np.where(mat == LEAF, ease_out_back(k), ease_out_cubic(k))
        pos = P["start"] + (P["target"] - P["start"]) * e[:, None]
        vis = np.clip((t - P["t0"]) / 0.3, 0, 1)

        # growth flash: fresh wood / leaves glow warm-white for a moment
        age = np.maximum(t - P["t0"], 0)
        flash = np.where(t >= P["t0"], np.exp(-age * 3.5), 0) * np.where(mat == WOOD, 0.9, 0.5)
        flash = np.where((mat == WOOD) | (mat == LEAF), flash, 0)

        autumn = smoothstep(*T_AUTUMN, t)
        col = P["col_a"] + (P["col_b"] - P["col_a"]) * autumn

        # dissolve: blown away by the wind
        f = np.clip((t - T_DISSOLVE - P["delay"]) / 1.6, 0, 1)
        pos = pos + P["drift"] * (f ** 2)[:, None] * 3.0
        vis = vis * (1 - f)

        glyph = P["glyph"].copy()
        normal = P["normal"]
        extra_pos, extra_col, extra_glyph, extra_vis = [], [], [], []

        # sparks spiralling into the seed
        S = self.spark
        if t < 4.5:
            kk = np.clip((t - S["off"]) / S["dur"], 0, 1)
            ke = kk ** 1.6
            rad = S["r0"] * (1 - ke)
            ang = S["a0"] + ke * 7
            sp = np.stack([rad * np.cos(ang), S["h0"] + (0.45 - S["h0"]) * ke, rad * np.sin(ang)], 1)
            sv = np.sin(np.pi * np.clip(kk, 0, 1)) * (kk > 0) * (kk < 1)
            extra_pos.append(sp)
            extra_col.append(np.tile([1.0, 0.72, 0.38], (self.n_spark, 1)))
            extra_glyph.append(S["glyph"])
            extra_vis.append(sv)

        # falling leaves
        F = self.fall
        tt = t - T_FALL_START - F["off"]
        if tt.max() > 0:
            cyc = np.floor(np.maximum(tt, 0) / F["life"]).astype(np.int64)
            a = np.mod(np.maximum(tt, 0), F["life"])
            src = self.leaf_idx[(np.arange(self.n_fall) * 7919 + cyc * 104729) % len(self.leaf_idx)]
            base = P["target"][src]
            fp = base + np.stack([0.25 * a + 0.25 * np.sin(a * 2.2 + F["phase"]),
                                  -0.12 * a - 0.09 * a * a,
                                  0.2 * np.cos(a * 1.7 + F["phase"])], 1)
            fv = (tt > 0) * np.clip(a / 0.3, 0, 1) * (fp[:, 1] > 0.05) * (1 - smoothstep(T_DISSOLVE, T_DISSOLVE + 2.5, t))
            fc = (P["col_a"][src] + (P["col_b"][src] - P["col_a"][src]) * autumn) * 1.15
            extra_pos.append(fp)
            extra_col.append(fc)
            extra_glyph.append(F["glyph"])
            extra_vis.append(fv)

        if extra_pos:
            ne = sum(len(x) for x in extra_pos)
            pos = np.concatenate([pos] + extra_pos)
            col = np.concatenate([col] + extra_col)
            glyph = np.concatenate([glyph] + extra_glyph)
            vis = np.concatenate([vis] + extra_vis)
            flash = np.concatenate([flash, np.zeros(ne)])
            mat = np.concatenate([mat, np.zeros(ne, int)])
            normal = np.concatenate([normal, np.tile([0, 0, -1.0], (ne, 1))])
        return pos, normal, col, glyph, vis, flash, mat

    def project(self, pos, yaw, pitch):
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x, y, z = pos[:, 0], pos[:, 1] - SCENE_LIFT, pos[:, 2]
        xr = x * cy - z * sy
        zr = x * sy + z * cy
        y2 = y * cp + zr * sp
        z2 = -y * sp + zr * cp
        zc = z2 + CAM_DIST
        sx = W / 2 + xr * FOCAL / zc
        syy = H * 0.50 - y2 * FOCAL / zc
        return sx, syy, zc

    def rotate(self, v, yaw, pitch):
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x, y, z = v[:, 0], v[:, 1], v[:, 2]
        xr = x * cy - z * sy
        zr = x * sy + z * cy
        return np.stack([xr, y * cp + zr * sp, -y * sp + zr * cp], 1)

    def render(self, screen, t, yaw, pitch):
        pos, normal, col, glyph, vis, flash, mat = self.points_at(t)
        m = vis > 0.04
        pos, normal, col, glyph, vis, flash, mat = pos[m], normal[m], col[m], glyph[m], vis[m], flash[m], mat[m]

        sx, sy, zc = self.project(pos, yaw, pitch)
        c = (sx // self.cw).astype(int)
        r = (sy // self.ch).astype(int)
        ok = (c >= 0) & (c < self.cols) & (r >= 0) & (r < self.rows) & (zc > 0.5)
        c, r, zc = c[ok], r[ok], zc[ok]
        idx = np.where(ok)[0]

        # z-buffer: nearest point wins each character cell
        key = r * self.cols + c
        order = np.lexsort((zc, key))
        _, first = np.unique(key[order], return_index=True)
        sel = idx[order[first]]
        c, r, zc = c[order[first]], r[order[first]], zc[order[first]]

        L = normalize(np.array([-0.5, 0.8, -0.6]))
        n = self.rotate(normal[sel], yaw, pitch)
        lam = np.clip(n @ L, 0, 1)
        m_ = mat[sel]
        shade = np.where(m_ == PEBBLE, 0.55 + 0.45 * lam,
                np.where(m_ == GROUND, 1.0,
                np.where(m_ == 0, 1.0, 0.28 + 0.72 * lam)))
        fog = np.clip(1.15 - (zc - (CAM_DIST - 3)) / 9, 0.4, 1)
        rgb = col[sel] * (shade * fog * vis[sel])[:, None] + flash[sel][:, None] * np.array([1.0, 0.85, 0.6])
        q = np.clip(rgb * 15 + 0.5, 0, 15).astype(int)

        g = glyph[sel].copy()
        need = g < 0
        leaf = need & (m_ == LEAF)
        g[leaf] = TEXT_IDX[(c[leaf] + r[leaf] * 3) % len(TEXT)]
        ramp = need & ~leaf
        g[ramp] = RAMP_IDX[np.clip((lam[ramp] * 0.85 + 0.15) * (len(RAMP) - 1), 0, len(RAMP) - 1).astype(int)]

        keys = (g << 12) | (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]
        draw = (g != SPACE_IDX) & (q.sum(1) > 0)
        keys, xs, ys = keys[draw].tolist(), (c[draw] * self.cw).tolist(), (r[draw] * self.ch).tolist()

        self.layer.fill((0, 0, 0))
        gl = self.glyph
        self.layer.blits([(gl(k), (x, y)) for k, x, y in zip(keys, xs, ys)], doreturn=False)

        # compose: background, ground glow, text, bloom
        screen.fill(BG)
        gx, gy, _ = self.project(np.array([[0.1, 0.05, 0.0]]), yaw, pitch)
        intensity = (smoothstep(0.0, 2.0, t) * (1.0 - 0.45 * smoothstep(3.5, 7.0, t))
                     + 0.06 * math.sin(t * 2.3)) * (1 - smoothstep(T_DISSOLVE + 1.5, LOOP - 0.5, t))
        intensity += 0.25 * smoothstep(*T_AUTUMN, t) * (1 - smoothstep(T_DISSOLVE, T_DISSOLVE + 3, t))
        self.blit_glow(screen, self.glow, gx[0], gy[0], intensity)
        core = smoothstep(0.3, 1.8, t) * (1 - smoothstep(3.0, 4.6, t))
        cx, cy, _ = self.project(np.array([[0.15, 0.45, 0.0]]), yaw, pitch)
        self.blit_glow(screen, self.core, cx[0], cy[0], core * (0.9 + 0.1 * math.sin(t * 9)))

        screen.blit(self.layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        small = pygame.transform.smoothscale(self.layer, (W // 5, H // 5))
        small = pygame.transform.smoothscale(small, (W // 10, H // 10))
        bloom = pygame.transform.smoothscale(small, (W, H))
        screen.blit(bloom, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(bloom, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    @staticmethod
    def blit_glow(screen, sprite, x, y, k):
        if k <= 0.01:
            return
        s = sprite.copy()
        v = int(min(k, 1.5) / 1.5 * 255)
        s.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(s, (x - s.get_width() / 2, y - s.get_height() / 2), special_flags=pygame.BLEND_RGB_ADD)
        if k > 1.0:
            screen.blit(s, (x - s.get_width() / 2, y - s.get_height() / 2), special_flags=pygame.BLEND_RGB_ADD)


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
    scene = BonsaiScene(get_font())
    os.makedirs(out_dir, exist_ok=True)
    for i in range(int(fps * seconds)):
        t = i / fps
        scene.render(screen, t % LOOP, 0.6 + t * AUTO_SPIN, 0.30)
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
    pygame.display.set_caption("bonsai.py")
    scene = BonsaiScene(get_font())
    clock = pygame.time.Clock()

    t, yaw, pitch = 0.0, 0.6, 0.30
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
                elif e.key == pygame.K_s:
                    pygame.image.save(screen, f"bonsai_{int(t * 100):05d}.png")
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
