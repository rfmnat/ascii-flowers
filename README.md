# ASCII Flowers 🌸

3D flowers that grow and bloom in falling snow. Each one is drawn with ASCII characters and written in Python with pygame.

![Stargazer lily blooming](images/stargazer.gif)

Each flower is a real 3D model built from thousands of points. Every frame, the points are rotated, perspective-projected and depth-sorted. Each one then becomes a character based on how much light hits it, so brighter areas use denser characters like `@ 0 8 G` and shadows use `; : .`.

## The flowers

| | | |
|---|---|---|
| ![Stargazer lily](images/stargazer.png) | ![Fire lily](images/fire_lily.png) | ![Dahlia](images/dahlia.png) |
| **`stargazer_lily.py`**: pink Stargazer lily with ruffled white edges, speckles and rusty anthers | **`lily_snow.py`**: lily with curled-back petals and drifting pollen (fire, tiger, stargazer, white and yellow) | **`dahlia_bloom.py`**: about 100 petals in 9 rings, spaced by the golden angle and opening from the outside in |
| ![Christmas rose](images/christmas_rose.png) | ![Bonsai](images/bonsai.png) | |
| **`christmas_rose.py`**: a Christmas rose (hellebore) pushing up through a snowdrift | **`bonsai.py`**: a bonsai that grows from a seed of light, from the pot and pebbles up to the trunk and leaf pads written in `bonsai bonsai`, then turns autumn and blows away | |

## Running it

```bash
pip install -r requirements.txt
python stargazer_lily.py
```

In **Thonny**, install pygame with **Tools → Manage packages → search "pygame" → Install**, then open a file and press **F5**.

## Controls

| Input | Action |
|---|---|
| Drag with mouse | Spin and tilt the flower |
| Mouse wheel | Zoom in and out |
| ← / → (hold) | Blow the wind |
| ↑ / ↓ | More or less snow |
| C | Change colour or variety |
| Space | Pause and play |
| R | Grow it again from the start |
| Esc | Quit |

### Bonsai controls

`bonsai.py` has its own controls: drag to rotate, ↑ / ↓ to tilt, Space to pause, R to restart, S to save a screenshot, Esc to quit. Run `python bonsai.py --export frames` to save every frame as a PNG.

## How it works

- **Geometry:** each petal is a curved surface. Its centre line bends a little more along its length, which is what makes lily petals curl back. Width and cupping are added across the petal.
- **Projection:** points are rotated by the camera's spin and tilt, then divided by depth for perspective.
- **Depth buffer:** each character cell keeps only the point nearest the camera, so front petals hide the ones behind them.
- **Lighting:** the brightness of each point depends on the angle between its surface and a light, and that brightness picks the character from a ramp (`" .,:;i1tfLCG08@"`).
- **Speed:** the flower's points are cached and only rebuilt while it's growing. Only visible cells get a character and colour, and glyphs are pre-rendered and drawn in one `blits` call.
- **Glow:** a blurred, shrunken copy of each frame is added back on top.

## Performance

If it runs slowly, lower `COLS, ROWS` near the top of the file. That means fewer characters, so it's faster but less detailed.
