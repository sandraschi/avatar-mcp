# Fractal Generator

`avatarmcp.fractals` renders escape-time fractals with numpy. It is vectorized, so a
1920×1080 image with 4× anti-aliasing takes roughly 5–40 seconds depending on zoom depth.
Pillow (already installed with the project's dependencies) is used to write PNG and GIF files.

## Command line

```bash
uv run python -m avatarmcp.fractals                                  # Mandelbrot overview -> fractal.png
uv run python -m avatarmcp.fractals --preset spiral_galaxy -o spiral.png
uv run python -m avatarmcp.fractals --fractal julia --julia -0.4 0.6 --palette ocean -o julia.png
uv run python -m avatarmcp.fractals --center -0.7436 0.1318 --zoom 5000 --palette fire -o deep.png
uv run python -m avatarmcp.fractals --preset seahorse_valley --animate 60 --end-zoom 2000 -o zoom.gif
uv run python -m avatarmcp.fractals --gallery fractal_gallery        # every preset
```

Useful flags: `--width/--height`, `--supersample N` (1 disables anti-aliasing),
`--iterations`, `--density` (how fast colors cycle), `--offset` (rotate the palette),
`--power` (multibrot exponent), `--no-shading`.

## Python

```python
from dataclasses import replace
from avatarmcp.fractals import FractalSpec, PRESETS, render, save_png, zoom_frames, save_gif

save_png(render(FractalSpec(fractal="burning_ship", palette="fire")), "ship.png")
save_png(render(replace(PRESETS["dragon_julia"], width=3840, height=2160)), "dragon_4k.png")

frames = zoom_frames(FractalSpec(width=640, height=360), target=(-0.7436, 0.1318), frames=60, end_zoom=1e4)
save_gif(frames, "zoom.gif")
```

`render()` returns an `(height, width, 3)` `uint8` array.

## What is available

**Fractals:** `mandelbrot`, `julia`, `multibrot` (z^p + c), `burning_ship`, `tricorn`, `newton` (z³ − 1).

**Palettes:** `classic`, `cosmic`, `fire`, `ocean`, `aurora`, `sunset`, `ice`, `psychedelic`, `monochrome`.
Add your own by putting a list of RGB stops into `PALETTES`.

**Presets:** `overview`, `seahorse_valley`, `elephant_valley`, `spiral_galaxy`, `mini_mandelbrot`,
`dragon_julia`, `dendrite_julia`, `rabbit_julia`, `spiral_julia`, `burning_ship_armada`, `tricorn`,
`multibrot_3`, `newton`.

## How it looks good

- **Continuous coloring.** The fractional escape count `n + 1 − log(log|z| / log R) / log p` with a
  bailout radius of 256 removes color banding.
- **Relief lighting.** Mandelbrot, Julia and Multibrot track the derivative dz/dc, so each pixel gets a
  surface normal. A directional light (`light_angle`) then gives an embossed 3D look.
- **Dark far field.** Colors start at the palette's dark end where points escape fastest, and that region
  is dimmed so the filaments near the set stand out.
- **Anti-aliasing.** Each pixel is the average of `supersample`² samples.

Zoom is limited to 1e13 by float64 precision.
