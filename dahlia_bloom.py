"""
Dahlia in the snow - an interactive 3D ASCII dahlia.

A stem grows up, a tight bud forms, and then ring
after ring of pointed, cupped petals unfurls from the outside in, while
snow falls around it in 3D.

Needs pygame. In Thonny: Tools > Manage packages > search "pygame" > Install.

Controls
  Drag with mouse ..... spin / tilt the flower
  Mouse wheel ......... zoom in / out
  Left / Right ........ blow the wind
  Up / Down ........... more / less snow
  C ................... change dahlia colour
  Space ............... pause / play
  R ................... grow it again from the start
  Esc ................. quit
"""
import math, random
import pygame

COLS, ROWS = 120, 46          # character grid (lower these if it's still slow)
FONT_SIZE = 14
PETAL_U, PETAL_V = 14, 6      # petal detail (points along / across each petal)
FPS = 30
CYCLE = 24.0                  # seconds before the animation replays
RAMP = " .,:;i1tfLCG08@"      # dark -> bright characters
GROUND = -1.15                # height of the snow surface
BG_TOP, BG_BOTTOM = (4, 8, 24), (14, 26, 52)    # night-sky gradient


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def mix(a, b, k):
    return a + (b - a) * k


def colour(r, g, b):
    q = lambda c: max(0, min(255, int(c) // 12 * 12))   # quantised for glyph cache
    return (q(r), q(g), q(b))


def noise(a, b):
    """Cheap repeatable pseudo-random 0..1 from two numbers."""
    return (math.sin(a * 127.1 + b * 311.7) * 43758.5453) % 1.0


# ---------------------------------------------------------------- scene data
random.seed(11)
FLAKES = [[random.uniform(-2.2, 2.2), random.uniform(-1.2, 2.6),
           random.uniform(-2.2, 2.2), random.uniform(0.15, 0.4),   # fall speed
           random.random()] for _ in range(1200)]
STAMENS = [(random.uniform(0, 2 * math.pi), random.uniform(0.35, 1.0))
           for _ in range(60)]


PALETTES = [  # (petal tip colour, colour deep in the flower)
    ("magenta",   (255, 140, 220), (235, 30, 150)),
    ("red",       (255, 95, 85),   (200, 15, 40)),
    ("orange",    (255, 185, 80),  (225, 70, 15)),
    ("yellow",    (255, 240, 120), (225, 145, 15)),
    ("purple",    (215, 150, 255), (130, 40, 220)),
    ("pink+white", (255, 248, 252), (230, 55, 140)),
]


# ---------------------------------------------------------------- geometry
def stem_points(grow):
    """Green stem rising out of the snow up to the flower head (at y=0)."""
    top = mix(GROUND, 0.0, grow)
    steps = 60
    for i in range(steps + 1):
        y = GROUND + (top - GROUND) * i / steps
        bend = 0.08 * math.sin((y - GROUND) * 2.2)
        for a in range(6):                          # make it a little tube
            ang = a * math.pi / 3
            nx, nz = math.cos(ang), math.sin(ang)
            yield (bend + nx * 0.035, y, nz * 0.035, (nx, 0, nz), 60, 150, 70)


def leaf_points(grow):
    """Two leaves near the base, unfolding as the stem grows."""
    if grow <= 0:
        return
    for side in (0, 1):
        ang = 0.6 + side * math.pi
        dx, dz = math.cos(ang), math.sin(ang)
        tx, tz = -dz, dx
        for i in range(30):
            u = i / 29
            r = 0.9 * grow * u
            y = GROUND + 0.26 + 0.3 * grow * math.sin(u * math.pi * 0.8)
            w = 0.16 * grow * math.sin(math.pi * u) * (1 + 0.15 * math.sin(u * 40))  # toothed edge
            for j in range(9):
                v = j / 4 - 1
                x = dx * r + tx * v * w
                z = dz * r + tz * v * w
                vein = 1 if abs(v) < 0.15 else 0
                yield (x, y - 0.06 * v * v, z, (0, 1, 0),
                       30 + 40 * vein, 105 + 50 * vein, 50)


GOLDEN = math.pi * (3 - math.sqrt(5))     # golden angle - how real flowers space petals
RINGS = 9                                 # ring 0 = outermost, RINGS-1 = innermost


def petal_points(t, open_k, grow, snow_k, n_u, n_v, palette):
    """Rings of narrow, pointed, cupped petals that open from the outside in."""
    (tr, tg, tb), (br, bg, bb) = palette
    pid = 0
    for ring in range(RINGS):
        inner = ring / (RINGS - 1)                     # 0 outer ... 1 inner
        count = int(mix(18, 7, inner))                  # fewer, smaller petals inside
        # each ring starts opening a little after the one outside it
        ring_open = ease(open_k * 1.5 - inner * 0.5)
        size = grow * mix(0.55, 1.0, open_k) * mix(1.0, 0.32, inner ** 0.9)
        length = 1.0 * size
        width = 0.30 * size
        th0 = mix(0.06, mix(1.50, 0.25, inner), ring_open)   # outer lie flat, inner stay upright
        curl = mix(-0.25, mix(0.35, -0.55, inner), ring_open) # outer droop, inner curl in
        lift = 0.10 * inner * grow                            # inner rings sit a bit higher
        nu = max(5, int(n_u * mix(1.0, 0.45, inner)))
        nv = max(4, int(n_v * mix(1.0, 0.6, inner)))

        for k in range(count):
            phi = k * 2 * math.pi / count + ring * GOLDEN    # stagger rings like a real dahlia
            dx, dz = math.cos(phi), math.sin(phi)
            tx, tz = -dz, dx
            r_acc, y_acc = 0.0, lift
            ds = length / nu
            pid += 1
            for i in range(nu + 1):
                u = i / nu
                th = th0 + curl * u
                st, ct = math.sin(th), math.cos(th)
                if i:
                    r_acc += st * ds
                    y_acc += ct * ds
                # pointed petal: widest about 60% along, then tapers to a tip
                w = width * math.sin(math.pi * min(1.0, u ** 1.4)) ** 0.7
                nx, ny, nz = ct * dx, -st, ct * dz
                # colour: deep at the base and in the inner rings, light at the tips
                c = clamp(u * 0.75 + (1 - inner) * 0.35)
                for j in range(nv + 1):
                    v = (j / nv) * 2 - 1
                    cup = 0.55 * w * (v * v - 0.5)              # strongly cupped / rolled
                    x = dx * r_acc + tx * v * w + nx * cup
                    y = y_acc + ny * cup
                    z = dz * r_acc + tz * v * w + nz * cup
                    r, g, b = mix(br, tr, c), mix(bg, tg, c), mix(bb, tb, c)
                    if abs(v) > 0.7 or u > 0.93:                 # dark outline per petal
                        r, g, b = r * 0.6, g * 0.45, b * 0.6
                    if snow_k > 0 and ring < 6 and noise(pid * 7 + i, j) < snow_k * u:
                        r, g, b = 255, 255, 255                  # snow settling on petals
                    yield x, y, z, (nx, ny, nz), r, g, b


def centre_points(t, open_k):
    """A tight golden button of unopened florets in the middle."""
    if open_k <= 0.3:
        return
    k = ease((open_k - 0.3) / 0.7)
    for i in range(70):
        a = i * GOLDEN
        rad = 0.11 * k * math.sqrt(i / 70)
        yield (math.cos(a) * rad, 0.2 + 0.05 * k * (1 - i / 70), math.sin(a) * rad, None,
               255, mix(150, 215, i / 70), 40)


# ---------------------------------------------------------------- renderer
_cache = {"key": None, "points": []}


def scene_points(t, view):
    """All the solid parts (snow, leaves, stem, flower) as a list of points.
    They only change while the flower is growing, so the list is cached and
    rebuilt only when something has visibly changed - this is the big speed-up."""
    stem_g = ease(t / 3.0)                          # stem pushes up out of the snow
    leaf_g = ease((t - 1.0) / 2.5)
    grow = ease((t - 2.5) / 2.0)                    # bud forms
    open_k = ease((t - 4.5) / 5.0)                  # petals open
    snow_k = 0.12 * ease((t - 10) / 10)             # snow settles on petals

    q = lambda v: round(v * 40)                     # rebuild only every 1/40th change
    key = (q(stem_g), q(leaf_g), q(grow), q(open_k), q(snow_k), view["palette"])
    if key == _cache["key"]:
        return _cache["points"]

    pts = []
    for x, y, z, n, r, g, b in leaf_points(leaf_g):
        pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
    if stem_g > 0:
        for x, y, z, n, r, g, b in stem_points(stem_g):
            pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
    if grow > 0:
        for x, y, z, n, r, g, b in petal_points(0, open_k, grow, snow_k, PETAL_U, PETAL_V,
                                                PALETTES[view["palette"]][1:]):
            pts.append((x, y, z, n[0], n[1], n[2], r, g, b))
        for x, y, z, n, r, g, b in centre_points(t, open_k):
            pts.append((x, y, z, None, 0, 0, r, g, b))
    _cache["key"], _cache["points"] = key, pts
    return pts


def render(t, cols, rows, view):
    zbuf = [[1e9] * cols for _ in range(rows)]
    hits = [[None] * cols for _ in range(rows)]

    spin, tilt, zoom = view["spin"], view["tilt"], view["zoom"]
    cs, sn = math.cos(spin), math.sin(spin)
    ct, st = math.cos(tilt), -math.sin(tilt)      # negative = camera looks down from above
    scale = min(rows * 0.36, cols * 0.16) * zoom
    xscale = scale * 2                              # characters are ~2x taller than wide
    cx, cy = cols / 2, rows * 0.38
    lx, ly, lz = 0.35, 0.85, -0.4
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln

    # 1. project every solid point; keep only the nearest one per character cell
    for x, y, z, nx, ny, nz, r, g, b in scene_points(t, view):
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
                lum = 1.0
            else:
                rnx = nx * cs - nz * sn
                rnz = nx * sn + nz * cs
                lum = 0.45 + 0.55 * abs(rnx * lx + (ny * ct - rnz * st) * ly
                                        + (ny * st + rnz * ct) * lz)
            hits[sy][sx] = (lum, r, g, b, None)

    # 2. falling snow, in 3D so it passes in front of and behind the flower
    wind_off = view["wind_off"]
    for x, y, z, speed, ph in FLAKES[:view["flakes"]]:
        fy = (y - t * speed) % 4.6 - 2.0
        fx = (x + wind_off * (0.6 + speed) + 2.2) % 4.4 - 2.2 + 0.15 * math.sin(t * 0.8 + ph * 12)
        fz = z + 0.15 * math.cos(t * 0.6 + ph * 9)
        x2 = fx * cs - fz * sn
        z2 = fx * sn + fz * cs
        y2 = fy * ct - z2 * st
        z3 = fy * st + z2 * ct
        p = 4.0 / (4.0 + z3)
        sx = int(cx + x2 * xscale * p)
        sy = int(cy - y2 * scale * p)
        if 0 <= sx < cols and 0 <= sy < rows and z3 < zbuf[sy][sx]:
            zbuf[sy][sx] = z3
            ch = "*" if ph > 0.75 else "+" if ph > 0.5 else "." if ph > 0.2 else "o"
            hits[sy][sx] = (0.6 + 0.4 * ph, 225, 235, 255, ch)

    # 3. turn only the visible cells into characters + colours
    flick = int(t * 10)
    top = len(RAMP) - 1
    out = []
    for sy, row in enumerate(hits):
        for sx, h in enumerate(row):
            if h is None:
                continue
            lum, r, g, b, ch = h
            if ch is None:
                n = noise(sx + flick, sy)
                ch = RAMP[max(1, min(top, int((lum * 0.85 + n * 0.2) * top)))]
            k = 0.4 + 0.6 * lum
            # shadows on white go a cold blue rather than grey
            out.append((sx, sy, ch, colour(r * k, g * k, b * (1.12 - 0.12 * k))))
    return out


# ---------------------------------------------------------------- window
def main():
    pygame.init()
    font = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", FONT_SIZE, bold=True)
    cw, ch = font.size("@")
    W, H = COLS * cw, ROWS * ch
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("dahlia_bloom.py")
    clock = pygame.time.Clock()
    canvas = pygame.Surface((W, H))
    glyphs = {}

    sky = pygame.Surface((W, H))
    for y in range(H):
        k = y / H
        sky.fill([int(mix(a, b, k)) for a, b in zip(BG_TOP, BG_BOTTOM)], (0, y, W, 1))

    view = {"spin": 0.0, "tilt": 0.55, "zoom": 1.0, "palette": 0,
            "flakes": 420, "wind_off": 0.0}
    wind, wind_target = 0.0, 0.0
    t = 0.0
    paused = False
    dragging = False
    last_drag = 0.0          # time since the mouse last moved the flower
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
                view["tilt"] = clamp(view["tilt"] + dy * 0.008, -0.2, 1.4)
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
                    view["flakes"] = min(len(FLAKES), view["flakes"] + 120)
                elif e.key == pygame.K_DOWN:
                    view["flakes"] = max(0, view["flakes"] - 120)

        # holding left/right blows the wind; it dies down when released
        keys = pygame.key.get_pressed()
        wind_target = (keys[pygame.K_RIGHT] - keys[pygame.K_LEFT]) * 1.5
        wind += (wind_target - wind) * min(1, dt * 3)
        view["wind_off"] += wind * dt

        if not paused:
            t = min(t + dt, CYCLE - 1.3)          # grows, then stays in bloom
            last_drag += dt
            if not dragging and last_drag > 2:    # slow auto-spin when left alone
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
        screen.blit(sky, (0, 0))
        screen.blit(canvas, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        glow.fill((140, 140, 140), special_flags=pygame.BLEND_RGB_MULT)   # softer glow
        screen.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
