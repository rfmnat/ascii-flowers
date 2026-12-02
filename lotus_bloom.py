"""
Lotus bloom - an interactive 3D ASCII lotus with swirling petals.

A whirlwind of petals spirals in and gathers into a bud. The bud rises on
its stem above round lily pads, then opens ring by ring: wide outer petals
first, the inner ones last, around a golden seed pod. Once it's open,
loose petals keep circling and tumbling around it in 3D.

Needs pygame. In Thonny: Tools > Manage packages > search "pygame" > Install.

Controls
  Drag with mouse ..... spin / tilt the flower
  Mouse wheel ......... zoom in / out
  Left / Right ........ speed up / reverse the petal swirl
  Up / Down ........... more / fewer swirling petals
  C ................... change lotus colour
  Space ............... pause / play
  R ................... play the whole bloom again
  Esc ................. quit
"""
import math, random
import pygame

COLS, ROWS = 120, 46          # character grid (lower these if it's slow)
FONT_SIZE = 14
FPS = 30
RAMP = " .,:;i1tfLCG08@"      # dark -> bright characters
BG_TOP, BG_BOTTOM = (6, 3, 10), (16, 6, 18)     # near-black with a hint of plum
PAD_Y = -1.0                  # height of the lily pads

PALETTES = [  # (name, colour at the petal base, colour at the tip)
    ("pink lotus",   (255, 232, 238), (235, 55, 135)),
    ("crimson",      (255, 195, 200), (200, 15, 50)),
    ("white",        (255, 252, 245), (250, 215, 205)),
    ("sacred blue",  (225, 235, 255), (70, 95, 235)),
    ("golden",       (255, 245, 200), (250, 165, 25)),
]


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def mix(a, b, k):
    return a + (b - a) * k


def colour(r, g, b):
    q = lambda c: max(0, min(255, int(c) // 12 * 12))   # quantised for the glyph cache
    return (q(r), q(g), q(b))


def noise(a, b):
    """Cheap repeatable pseudo-random 0..1 from two numbers."""
    return (math.sin(a * 127.1 + b * 311.7) * 43758.5453) % 1.0


# ---------------------------------------------------------------- the flower
RINGS = [  # (petals, length, width, open angle, curl, height)   outer -> inner
    (8, 0.88, 0.32, 1.30, 0.25, 0.00),
    (8, 0.82, 0.30, 0.90, 0.10, 0.02),
    (6, 0.72, 0.27, 0.50, 0.00, 0.05),
    (5, 0.56, 0.22, 0.22, -0.05, 0.08),
]


def petal_points(open_k, grow, palette, n_u=22, n_v=10):
    """Rings of pointed, boat-shaped petals that open from the outside in."""
    (br, bg, bb), (tr, tg, tb) = palette
    for ring, (count, length, width, th_open, curl_open, lift) in enumerate(RINGS):
        ring_open = ease(open_k * 1.6 - ring * 0.2)
        size = grow * mix(0.62, 1.0, ring_open)
        L, W = length * size, width * size
        th0 = mix(0.06, th_open, ring_open)              # bud: upright and closed
        curl = mix(-0.40, curl_open, ring_open)          # bud tips lean in and meet
        for k in range(count):
            phi = (k + 0.5 * (ring % 2)) * 2 * math.pi / count + ring * 0.3
            dx, dz = math.cos(phi), math.sin(phi)
            tx, tz = -dz, dx
            r_acc, y_acc = 0.0, lift * grow
            ds = L / n_u
            for i in range(n_u + 1):
                u = i / n_u
                th = th0 + curl * u * u
                st, ct = math.sin(th), math.cos(th)
                if i:
                    r_acc += st * ds
                    y_acc += ct * ds
                w = W * math.sin(math.pi * u ** 0.8) * (1.1 - 0.3 * u)    # pointed tip
                nx, ny, nz = ct * dx, -st, ct * dz
                for j in range(n_v + 1):
                    v = (j / n_v) * 2 - 1
                    cup = 0.5 * w * v * v                    # deep boat shape
                    x = dx * r_acc + tx * v * w + nx * cup
                    y = y_acc + ny * cup
                    z = dz * r_acc + tz * v * w + nz * cup
                    # white at the base, blushing to the palette colour at the tip/edges
                    c = clamp(u ** 1.6 + 0.35 * v * v * u)
                    r, g, b = mix(br, tr, c), mix(bg, tg, c), mix(bb, tb, c)
                    if abs(math.sin(v * 7)) < 0.12:          # fine veins
                        r, g, b = r * 0.88, g * 0.82, b * 0.88
                    if abs(v) > 0.8:                          # darker rim so petals stand apart
                        r, g, b = r * 0.6, g * 0.5, b * 0.6
                    yield x, y, z, (nx, ny, nz), r, g, b


def seed_pod_points(open_k):
    """Golden seed pod with seed holes, ringed by yellow stamens."""
    k = ease((open_k - 0.25) / 0.6)
    if k <= 0:
        return
    top = 0.16 * k + 0.04
    for i in range(140):                                 # flat top of the pod
        a = i * 2.39996                                  # golden angle spiral
        rad = 0.13 * k * math.sqrt(i / 140)
        hole = (i % 9 == 0) and i > 8                    # dark seed holes
        col = (110, 120, 40) if hole else (225, 220, 90)
        yield math.cos(a) * rad, top, math.sin(a) * rad, (0, 1, 0), *col
    for i in range(10):                                  # sides of the pod
        y = top * i / 10
        for a in range(18):
            ang = a * math.pi / 9
            rad = 0.13 * k * (0.75 + 0.25 * i / 10)
            yield (math.cos(ang) * rad, y, math.sin(ang) * rad,
                   (math.cos(ang), 0, math.sin(ang)), 170, 190, 70)
    for s in range(48):                                  # stamens around the pod
        ang = s * 2 * math.pi / 48
        dx, dz = math.cos(ang), math.sin(ang)
        for i in range(6):
            u = i / 5
            rad = 0.14 * k + 0.08 * k * u
            yield dx * rad, 0.02 + 0.14 * k * u, dz * rad, None, 255, mix(200, 235, u), 60


def stem_points(grow):
    """Stem rising from the water up to the flower head."""
    top = mix(PAD_Y, -0.02, grow)
    for i in range(41):
        y = PAD_Y + (top - PAD_Y) * i / 40
        for a in range(6):
            ang = a * math.pi / 3
            nx, nz = math.cos(ang), math.sin(ang)
            yield nx * 0.04, y, nz * 0.04, (nx, 0, nz), 70, 150, 75


PADS = [(0.4, 0.62, 0.42), (2.5, 0.6, 0.38), (4.4, 0.58, 0.36)]


def pad_points(grow):
    """Round lily pads with radial veins and a wavy rim."""
    if grow <= 0:
        return
    for p, (ang, dist, size) in enumerate(PADS):
        R = size * grow
        cx, cz = math.cos(ang) * dist, math.sin(ang) * dist
        for i in range(1, 15):
            rr = R * i / 14
            n = max(8, int(56 * i / 14))
            for a in range(n):
                th = a * 2 * math.pi / n
                y = PAD_Y + 0.06 * (rr / max(R, 0.01)) ** 2 + 0.02 * math.sin(th * 7 + p) * (i / 14)
                vein = abs(math.sin(th * 8)) < 0.15
                col = (90, 175, 85) if vein else (40, 125, 60)
                yield cx + math.cos(th) * rr, y, cz + math.sin(th) * rr, (0, 1, 0), *col


# ---------------------------------------------------------------- swirling petals
random.seed(3)
SWIRL = [dict(a=random.uniform(0, 2 * math.pi), r=random.uniform(0.95, 1.6),
              h=random.uniform(-0.8, 1.3), spd=random.uniform(0.25, 0.55),
              tr=(random.uniform(0.8, 2.2), random.uniform(0.6, 1.8)),
              ph=random.random(), size=random.uniform(0.45, 0.75))
         for _ in range(90)]

# one small petal shape (local coordinates), reused for every flying petal
PETAL_TEMPLATE = []
for _i in range(9):
    _u = _i / 8
    _w = 0.07 * math.sin(math.pi * _u ** 0.8)
    for _j in range(5):
        _v = _j / 2 - 1
        PETAL_TEMPLATE.append((_v * _w, 0.025 * _v * _v, _u * 0.2 - 0.1, _u))


def swirl_state(p, t):
    """Where one flying petal is and how big it is (0 = hidden)."""
    gather = ease(t / 3.4)                               # opening vortex pulls them in
    if t < 3.6:
        r = mix(p["r"], 0.05, gather)
        ang = p["a"] + 7.0 * gather + p["spd"] * t
        y = mix(p["h"], 0.15, gather) + 0.2 * math.sin(t * 2 + p["ph"] * 9) * (1 - gather)
        return r, ang, y, 1 - ease((gather - 0.85) / 0.15)
    appear = ease((t - 9.0) / 2.5)                       # after the bloom they swirl again
    if appear <= 0:
        return 0, 0, 0, 0
    ang = p["a"] + p["spd"] * t + p["spin_off"]
    r = p["r"] + 0.15 * math.sin(t * 0.7 + p["ph"] * 6)
    y = (p["h"] - t * 0.12 * p["spd"] + 1.0) % 2.6 - 1.0  # slowly drift down, wrap to top
    return r, ang, y, appear


# ---------------------------------------------------------------- renderer
_cache = {"key": None, "points": []}


def scene_points(t, view):
    """The flower, stem and pads. Cached: only rebuilt while they're changing."""
    grow = ease((t - 2.8) / 1.8)                         # bud forms from the vortex
    stem_g = ease((t - 3.8) / 2.0)
    pad_g = ease((t - 4.3) / 2.5)
    open_k = ease((t - 6.0) / 5.5)
    q = lambda v: round(v * 40)
    key = (q(grow), q(stem_g), q(pad_g), q(open_k), view["palette"])
    if key == _cache["key"]:
        return _cache["points"]
    pts = []
    for x, y, z, n, r, g, b in pad_points(pad_g):
        pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
    if stem_g > 0:
        for x, y, z, n, r, g, b in stem_points(stem_g):
            pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
    if grow > 0:
        for x, y, z, n, r, g, b in petal_points(open_k, grow, PALETTES[view["palette"]][1:]):
            pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
        for x, y, z, n, r, g, b in seed_pod_points(open_k):
            if n is None:
                pts.append((x, y, z, None, 0, 0, r, g, b))
            else:
                pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
    _cache["key"], _cache["points"] = key, pts
    return pts


def render(t, cols, rows, view):
    zbuf = [[1e9] * cols for _ in range(rows)]
    hits = [[None] * cols for _ in range(rows)]

    spin, tilt, zoom = view["spin"], view["tilt"], view["zoom"]
    cs, sn = math.cos(spin), math.sin(spin)
    ct, st = math.cos(tilt), -math.sin(tilt)            # negative = camera looks down
    scale = min(rows * 0.5, cols * 0.22) * zoom
    xscale = scale * 2                                   # characters are ~2x taller than wide
    cx, cy = cols / 2, rows * 0.52
    lx, ly, lz = 0.35, 0.85, -0.4
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln

    def project(x, y, z, nx, ny, nz, r, g, b, glow=1.0):
        x2 = x * cs - z * sn
        z2 = x * sn + z * cs
        y2 = y * ct - z2 * st
        z3 = y * st + z2 * ct
        p = 4.0 / (4.0 + z3)
        sx = int(cx + x2 * xscale * p)
        sy = int(cy - y2 * scale * p)
        if 0 <= sx < cols and 0 <= sy < rows and z3 < zbuf[sy][sx]:
            zbuf[sy][sx] = z3
            if nx is None:
                lum = glow
            else:
                rnx = nx * cs - nz * sn
                rnz = nx * sn + nz * cs
                lum = glow * (0.45 + 0.55 * abs(rnx * lx + (ny * ct - rnz * st) * ly
                                                + (ny * st + rnz * ct) * lz))
            hits[sy][sx] = (lum, r, g, b)

    # 1. the flower, stem and pads (cached geometry)
    for pt in scene_points(t, view):
        project(*pt)

    # 2. swirling petals: each is a small petal shape, tumbling as it flies
    (br, bg, bb), (tr, tg, tb) = PALETTES[view["palette"]][1:]
    for p in SWIRL[:view["swirl"]]:
        p.setdefault("spin_off", 0.0)
        p["spin_off"] = view["swirl_off"] * (0.6 + p["spd"])
        r, ang, py, vis = swirl_state(p, t)
        if vis <= 0.02:
            continue
        px, pz = math.cos(ang) * r, math.sin(ang) * r
        a1 = t * p["tr"][0] + p["ph"] * 10                # tumble around two axes
        a2 = t * p["tr"][1] + p["ph"] * 7
        c1, s1, c2, s2 = math.cos(a1), math.sin(a1), math.cos(a2), math.sin(a2)
        size = p["size"] * mix(0.4, 1.0, vis)
        nx0, ny0, nz0 = 0.0, 1.0, 0.0
        ny1, nz1 = ny0 * c1 - nz0 * s1, ny0 * s1 + nz0 * c1
        nx2, nz2 = nx0 * c2 + nz1 * s2, -nx0 * s2 + nz1 * c2
        for lx_, ly_, lz_, u in PETAL_TEMPLATE:
            lx_, ly_, lz_ = lx_ * size, ly_ * size, lz_ * size
            y1 = ly_ * c1 - lz_ * s1
            z1 = ly_ * s1 + lz_ * c1
            x2 = lx_ * c2 + z1 * s2
            z2 = -lx_ * s2 + z1 * c2
            c = clamp(0.35 + u * 0.65)
            project(px + x2, py + y1, pz + z2, nx2, ny1, nz2,
                    mix(br, tr, c), mix(bg, tg, c), mix(bb, tb, c), glow=vis)

    # 3. turn only the visible cells into characters + colours
    flick = int(t * 10)
    top = len(RAMP) - 1
    out = []
    for sy, row in enumerate(hits):
        for sx, h in enumerate(row):
            if h is None:
                continue
            lum, r, g, b = h
            n = noise(sx + flick, sy)
            ch = RAMP[max(1, min(top, int((lum * 0.85 + n * 0.2) * top)))]
            k = 0.5 + 0.5 * lum
            out.append((sx, sy, ch, colour(r * k, g * k, b * k)))
    return out


# ---------------------------------------------------------------- window
def main():
    pygame.init()
    font = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", FONT_SIZE, bold=True)
    cw, ch = font.size("@")
    W, H = COLS * cw, ROWS * ch
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("lotus_bloom.py")
    clock = pygame.time.Clock()
    canvas = pygame.Surface((W, H))
    glyphs = {}

    sky = pygame.Surface((W, H))
    for y in range(H):
        k = y / H
        sky.fill([int(mix(a, b, k)) for a, b in zip(BG_TOP, BG_BOTTOM)], (0, y, W, 1))

    view = {"spin": 0.0, "tilt": 0.45, "zoom": 1.0, "palette": 0,
            "swirl": 45, "swirl_off": 0.0}
    swirl_boost = 0.0
    t = 0.0
    paused = False
    dragging = False
    last_drag = 0.0
    running = True

    while running:
        dt = clock.tick(FPS) / 1000
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                dragging = True
            elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                dragging = False
            elif e.type == pygame.MOUSEMOTION and dragging:
                dx, dy = e.rel
                view["spin"] -= dx * 0.01
                view["tilt"] = clamp(view["tilt"] + dy * 0.008, -0.3, 1.4)
                last_drag = 0.0
            elif e.type == pygame.MOUSEWHEEL:
                view["zoom"] = clamp(view["zoom"] * (1.1 ** e.y), 0.4, 3.0)
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_SPACE:
                    paused = not paused
                elif e.key == pygame.K_r:
                    t = 0.0
                elif e.key == pygame.K_c:
                    view["palette"] = (view["palette"] + 1) % len(PALETTES)
                elif e.key == pygame.K_UP:
                    view["swirl"] = min(len(SWIRL), view["swirl"] + 9)
                elif e.key == pygame.K_DOWN:
                    view["swirl"] = max(0, view["swirl"] - 9)

        # hold left/right to push the swirl faster one way or the other
        keys = pygame.key.get_pressed()
        target = (keys[pygame.K_RIGHT] - keys[pygame.K_LEFT]) * 2.5
        swirl_boost += (target - swirl_boost) * min(1, dt * 3)
        view["swirl_off"] += swirl_boost * dt

        if not paused:
            t += dt
            last_drag += dt
            if not dragging and last_drag > 2:
                view["spin"] += dt * 0.25

        canvas.fill((0, 0, 0))
        batch = []
        for x, y, c, col in render(t, COLS, ROWS, view):
            img = glyphs.get((c, col))
            if img is None:
                img = glyphs[(c, col)] = font.render(c, True, col)
            batch.append((img, (x * cw, y * ch)))
        canvas.blits(batch, doreturn=False)

        glow = pygame.transform.smoothscale(
            pygame.transform.smoothscale(canvas, (W // 6, H // 6)), (W, H))
        glow.fill((150, 150, 150), special_flags=pygame.BLEND_RGB_MULT)
        screen.blit(sky, (0, 0))
        screen.blit(canvas, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
