"""
Winter bloom - a 3D ASCII Christmas rose (hellebore) growing out of the snow.

A stem pushes up through a snowdrift, a bud forms and opens into five
broad white petals with a pink blush and a golden centre, while snow
falls all around in 3D and slowly settles on the ground and the petals.

Needs pygame. In Thonny: Tools > Manage packages > search "pygame" > Install.

Controls
  Drag with mouse ..... spin / tilt the flower
  Mouse wheel ......... zoom in / out
  Left / Right ........ blow the wind
  Up / Down ........... more / less snow
  C ................... change petal colour
  Space ............... pause / play
  R ................... grow it again from the start
  Esc ................. quit
"""
import math, random
import pygame

COLS, ROWS = 120, 46          # character grid (lower these if it's still slow)
FONT_SIZE = 14
PETAL_U, PETAL_V = 50, 26     # petal detail (points along / across each petal)
FPS = 30
CYCLE = 24.0                  # seconds before the animation replays
RAMP = " .,:;i1tfLCG08@"      # dark -> bright characters
N_PETALS = 5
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
MOUND_R = 1.35
MOUND = [(a * 2 * math.pi / 140 + (i % 2) * 0.022, MOUND_R * ((i + 0.5) / 26) ** 0.5)
         for i in range(26) for a in range(140)]                    # snow ground points
STAMENS = [(random.uniform(0, 2 * math.pi), random.uniform(0.35, 1.0))
           for _ in range(60)]


PALETTES = [  # (petal colour, blush near the centre)
    ("white",  (250, 250, 255), (225, 120, 175)),
    ("pink",   (255, 175, 205), (205, 60, 125)),
    ("red",    (235, 45, 65),   (150, 20, 50)),
    ("purple", (190, 145, 255), (110, 40, 165)),
    ("ice",    (175, 225, 255), (70, 130, 230)),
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


def petal_points(t, open_k, grow, snow_k, n_u, n_v, palette):
    """Five broad rounded petals: white, pink blush at the base, snow-dusted."""
    for k in range(N_PETALS):
        phi = 2 * math.pi * k / N_PETALS
        dx, dz = math.cos(phi), math.sin(phi)
        tx, tz = -dz, dx
        size = grow * mix(0.5, 1.0, open_k)          # bud is small, swells as it opens
        length = 0.95 * size
        width = 0.40 * size

        th0 = mix(0.10, 1.05, open_k)                   # bud: upright, open: wide saucer
        curl = mix(-0.35, 0.45, open_k)
        flutter = 0.04 * open_k * math.sin(t * 1.1 + k * 1.7)

        r_acc, y_acc = 0.0, 0.0
        ds = length / n_u
        for i in range(n_u + 1):
            u = i / n_u
            th = th0 + curl * u + flutter * u
            st, ct = math.sin(th), math.cos(th)
            if i:
                r_acc += st * ds
                y_acc += ct * ds
            w = width * math.sin(math.pi * min(1.0, u * 0.92 + 0.08)) ** 0.55   # rounded tip
            nx, ny, nz = ct * dx, -st, ct * dz
            blush = clamp(1 - u / 0.4) ** 1.5           # pink near the centre
            for j in range(n_v + 1):
                v = (j / n_v) * 2 - 1
                cup = 0.25 * w * v * v
                x = dx * r_acc + tx * v * w + nx * cup
                y = y_acc + ny * cup
                z = dz * r_acc + tz * v * w + nz * cup
                vein = 0.12 * (1 - abs(math.sin(v * 9)))      # faint veins
                (pr, pg, pb), (br, bg, bb) = palette
                r, g, b = mix(pr, br, blush), mix(pg, bg, blush), mix(pb, bb, blush)
                r, g, b = r - 40 * vein, g - 40 * vein, b - 10 * vein
                if abs(v) > 0.82 or u > 0.96:                  # soft pink outline per petal
                    r, g, b = r * 0.85, g * 0.55, b * 0.8
                bud = (1 - open_k) * 0.7                       # closed bud is green-white
                r, g, b = mix(r, 150, bud), mix(g, 215, bud), mix(b, 150, bud)
                # snow settling on the upper side of the petals
                if snow_k > 0 and noise(k * 50 + i, j) < snow_k * (0.3 + 0.7 * u):
                    r, g, b = 255, 255, 255
                yield x, y, z, (nx, ny, nz), r, g, b


def centre_points(t, open_k):
    """Ring of golden stamens with a green heart."""
    if open_k <= 0:
        return
    for a in range(24):                                 # green pistils
        ang = a * math.pi / 12
        yield (0.05 * math.cos(ang), 0.05 + 0.04 * (a % 3), 0.05 * math.sin(ang),
               None, 120, 200, 80)
    for ang, ln in STAMENS:
        L = 0.36 * ln * open_k
        dx, dz = math.cos(ang), math.sin(ang)
        for i in range(7):
            u = i / 6
            yield (dx * L * u, 0.02 + 0.5 * L * u, dz * L * u, None,
                   255, mix(170, 225, u), mix(40, 110, u))
        yield (dx * L, 0.02 + 0.5 * L + 0.02, dz * L, None, 255, 240, 120)   # pollen tip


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
    snow_k = 0.35 * ease((t - 10) / 10)             # snow settles on petals
    drift = 0.15 + 0.12 * ease(t / 15)              # snow on the ground deepens

    q = lambda v: round(v * 40)                     # rebuild only every 1/40th change
    key = (q(stem_g), q(leaf_g), q(grow), q(open_k), q(snow_k), q(drift), view["palette"])
    if key == _cache["key"]:
        return _cache["points"]

    pts = []
    for ang, rad in MOUND:                          # snowy ground
        x, z = math.cos(ang) * rad, math.sin(ang) * rad
        h = drift * (1 - (rad / MOUND_R) ** 2) + 0.04 * math.sin(x * 5) * math.cos(z * 4)
        pts.append((x, GROUND + h, z, 0, 1, 0, 235, 242, 255))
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
        fy = (y - t * speed) % 3.8 - 1.2
        if fy < GROUND:
            continue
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
    pygame.display.set_caption("christmas_rose.py")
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
        screen.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
