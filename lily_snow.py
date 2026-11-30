"""
Lily in the snow - an interactive 3D ASCII lily.

A stem grows up, a long bud forms, then six petals open and curl back
(three inner, three outer), turning gold at the tips. Stamens rise, pollen
drifts up, and snow falls around it all in 3D.

Needs pygame. In Thonny: Tools > Manage packages > search "pygame" > Install.

Controls
  Drag with mouse ..... spin / tilt the flower
  Mouse wheel ......... zoom in / out
  Left / Right ........ blow the wind
  Up / Down ........... more / less snow
  C ................... change lily type
  Space ............... pause / play
  R ................... grow it again from the start
  Esc ................. quit
"""
import math, random
import pygame

COLS, ROWS = 120, 46          # character grid (lower these if it's still slow)
FONT_SIZE = 14
PETAL_U, PETAL_V = 46, 20     # petal detail (points along / across each petal)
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


PALETTES = [  # (name, colour at the base, colour at the tip, speckles?, anther colour)
    ("fire",      (255, 25, 15),   (255, 215, 45),  False, (255, 220, 70)),
    ("tiger",     (255, 95, 15),   (255, 150, 45),  True,  (150, 50, 20)),
    ("stargazer", (215, 25, 105),  (255, 235, 245), True,  (170, 60, 30)),
    ("white",     (185, 230, 140), (255, 255, 250), False, (230, 150, 40)),
    ("yellow",    (255, 165, 10),  (255, 245, 125), False, (190, 80, 20)),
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


N_PETALS = 6


def petal_points(t, open_k, grow, snow_k, n_u, n_v, palette):
    """Six long petals (3 inner + 3 outer) that open wide and curl back."""
    (br, bg, bb), (tr, tg, tb), speckled, _ = palette
    for k in range(N_PETALS):
        phi = 2 * math.pi * k / N_PETALS
        inner = k % 2
        dx, dz = math.cos(phi), math.sin(phi)
        tx, tz = -dz, dx
        length = 0.95 * grow * (1.0 if inner else 1.08)
        width = grow * (0.22 if inner else 0.17)
        # bud: long, upright and closed.  open: flare out and curl right back
        th0 = mix(0.05, 0.85 + 0.1 * inner, open_k)
        curl = mix(-0.15, 1.35 + 0.25 * inner, open_k)

        r_acc, y_acc = 0.0, 0.0
        ds = length / n_u
        for i in range(n_u + 1):
            u = i / n_u
            th = th0 + curl * u * u
            st, ct = math.sin(th), math.cos(th)
            if i:
                r_acc += st * ds
                y_acc += ct * ds
            w = width * math.sin(math.pi * u ** 0.75) * (1.15 - 0.4 * u)   # pointed tip
            nx, ny, nz = ct * dx, -st, ct * dz
            tip = clamp((u - 0.45) / 0.45) ** 1.3
            for j in range(n_v + 1):
                v = (j / n_v) * 2 - 1
                cup = 0.35 * w * v * v
                x = dx * r_acc + tx * v * w + nx * cup
                y = y_acc + ny * cup
                z = dz * r_acc + tz * v * w + nz * cup
                vein = clamp(1 - abs(v) * 5) * 0.6            # golden stripe down the middle
                c = clamp(tip + vein * (0.3 + 0.7 * u))
                r, g, b = mix(br, tr, c), mix(bg, tg, c), mix(bb, tb, c)
                if open_k < 1:                                  # buds start out green
                    gk = (1 - open_k) * 0.65
                    r, g, b = mix(r, 90, gk), mix(g, 170, gk), mix(b, 80, gk)
                # tiger / stargazer speckles on the inner half of each petal
                if speckled and 0.12 < u < 0.6 and abs(v) < 0.75 and noise(k * 40 + i, j) < 0.12:
                    r, g, b = r * 0.35, g * 0.2, b * 0.25
                if abs(v) > 0.85:                               # slightly darker edges
                    r, g, b = r * 0.75, g * 0.7, b * 0.75
                if snow_k > 0 and noise(k * 90 + i, j + 7) < snow_k * u:
                    r, g, b = 255, 255, 255                    # snow settling on petals
                yield x, y, z, (nx, ny, nz), r, g, b


def centre_points(t, open_k):
    """Six stamens curving up and out, plus the pistil in the middle."""
    rise = 0.75 * ease((open_k - 0.45) / 0.55)
    if rise <= 0:
        return
    anther = PALETTES[_palette[0]][4]
    for k in range(N_PETALS + 1):
        central = k == N_PETALS
        phi = 2 * math.pi * (k + 0.5) / N_PETALS
        dx, dz = math.cos(phi), math.sin(phi)
        spread = 0.0 if central else 0.35
        L = rise * (0.95 if central else 1.15)
        for i in range(27):
            u = i / 26
            r = spread * L * u * u * 1.4
            x, y, z = dx * r, L * u, dz * r
            if central:
                yield x, y, z, None, mix(150, 220, u), mix(200, 240, u), mix(120, 150, u)
            else:
                yield x, y, z, None, mix(120, 230, u), mix(190, 220, u), mix(90, 120, u)
        if not central:                                          # anther on the tip
            for a in range(10):
                ang = a * math.pi / 5
                yield (x + 0.05 * math.cos(ang), y + 0.025 * math.sin(ang), z, None) + anther
        else:                                                    # sticky stigma
            for a in range(6):
                ang = a * math.pi / 3
                yield (x + 0.03 * math.cos(ang), y + 0.02, z + 0.03 * math.sin(ang), None,
                       200, 240, 170)


_palette = [0]       # current lily type (read by centre_points for anther colour)
random.seed(5)
POLLEN = [(random.randrange(N_PETALS), random.random(), random.uniform(-1, 1),
           random.uniform(-1, 1)) for _ in range(70)]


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

    _palette[0] = view["palette"]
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
    scale = min(rows * 0.48, cols * 0.21) * zoom
    xscale = scale * 2                              # characters are ~2x taller than wide
    cx, cy = cols / 2, rows * 0.56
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

    # pollen drifting up from the anthers once the lily is open
    rise = 0.75 * ease((ease((t - 4.5) / 5.0) - 0.45) / 0.55)
    if rise > 0.4:
        gold = PALETTES[view["palette"]][4]
        for k, ph, ox, oz in POLLEN:
            age = (t * 0.25 + ph) % 1.0
            phi = 2 * math.pi * (k + 0.5) / N_PETALS
            px = math.cos(phi) * 0.45 * rise / 0.75 + ox * 0.6 * age + 0.1 * math.sin(t + ph * 9)
            pz = math.sin(phi) * 0.45 * rise / 0.75 + oz * 0.6 * age
            py = rise + age * 1.0
            x2 = px * cs - pz * sn
            z2 = px * sn + pz * cs
            y2 = py * ct - z2 * st
            z3 = py * st + z2 * ct
            p = 4.0 / (4.0 + z3)
            sx = int(cx + x2 * xscale * p)
            sy = int(cy - y2 * scale * p)
            if 0 <= sx < cols and 0 <= sy < rows and z3 < zbuf[sy][sx]:
                zbuf[sy][sx] = z3
                fade = (1 - age) * clamp((rise - 0.4) * 3)
                hits[sy][sx] = (fade, gold[0], gold[1], gold[2], "." if age > 0.5 else "*")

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
    pygame.display.set_caption("lily_snow.py")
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
