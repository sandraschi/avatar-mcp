"""Fractal generator: vectorized escape-time fractals with smooth coloring.

Pure numpy; Pillow is only needed to write PNG/GIF files.

Fractals: mandelbrot, julia, multibrot (z^p + c), burning_ship, tricorn, newton (z^3 - 1).
Rendering features: continuous (band-free) coloring, cyclic gradient palettes,
derivative-based relief lighting, supersampled anti-aliasing, zoom animations.

Example::

    from avatarmcp.fractals import FractalSpec, render, save_png, PRESETS

    save_png(render(FractalSpec(width=1280, height=720)), "mandelbrot.png")
    save_png(render(PRESETS["seahorse_valley"]), "seahorse.png")

CLI::

    uv run python -m avatarmcp.fractals --preset seahorse_valley -o seahorse.png
    uv run python -m avatarmcp.fractals --gallery fractal_gallery
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

FRACTAL_TYPES = ("mandelbrot", "julia", "multibrot", "burning_ship", "tricorn", "newton")

# Bailout radius. Large values make the smooth-iteration estimate accurate.
_BAILOUT = 256.0
_INTERIOR = np.array([0.02, 0.02, 0.05], dtype=np.float64)

# Cyclic gradients as RGB stops (0-255). The last stop blends back into the first.
PALETTES: dict[str, list[tuple[int, int, int]]] = {
    "classic": [(0, 7, 100), (32, 107, 203), (237, 255, 255), (255, 170, 0), (0, 2, 0)],
    "cosmic": [
        (0, 0, 10),
        (40, 10, 90),
        (140, 40, 200),
        (255, 120, 200),
        (255, 230, 250),
        (100, 200, 255),
        (20, 60, 160),
    ],
    "fire": [(10, 0, 0), (120, 10, 0), (230, 80, 0), (255, 190, 40), (255, 250, 200), (230, 80, 0), (120, 10, 0)],
    "ocean": [(0, 10, 30), (0, 60, 110), (0, 150, 180), (150, 230, 230), (240, 255, 255), (0, 150, 180), (0, 60, 110)],
    "aurora": [(5, 10, 30), (20, 120, 100), (80, 220, 140), (200, 255, 200), (120, 80, 200), (40, 20, 90)],
    "sunset": [
        (20, 5, 40),
        (110, 20, 90),
        (230, 70, 80),
        (255, 170, 80),
        (255, 235, 170),
        (230, 70, 80),
        (110, 20, 90),
    ],
    "ice": [(0, 0, 20), (30, 60, 140), (140, 190, 255), (255, 255, 255), (140, 190, 255), (30, 60, 140)],
    "psychedelic": [(255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255)],
    "monochrome": [(0, 0, 0), (255, 255, 255)],
}

# Default view (center_x, center_y, half-height of the view at zoom 1) per fractal type.
_DEFAULT_VIEWS: dict[str, tuple[float, float, float]] = {
    "mandelbrot": (-0.6, 0.0, 1.25),
    "julia": (0.0, 0.0, 1.2),
    "multibrot": (0.0, 0.0, 1.4),
    "burning_ship": (-0.45, -0.45, 1.1),
    "tricorn": (-0.3, 0.0, 1.4),
    "newton": (0.0, 0.0, 1.5),
}


@dataclass(frozen=True)
class FractalSpec:
    """Everything needed to render one image.

    ``center_x``/``center_y`` default to a good overview of the chosen fractal.
    ``zoom`` multiplies magnification (2.0 shows half the width).
    ``max_iterations`` of None picks a value that grows with zoom.
    ``color_density`` scales how quickly colors cycle; ``color_offset`` rotates the palette.
    ``shading`` adds relief lighting (mandelbrot, julia, multibrot only).
    ``supersample`` renders at N x N samples per pixel for anti-aliasing.
    """

    fractal: str = "mandelbrot"
    width: int = 1920
    height: int = 1080
    center_x: float | None = None
    center_y: float | None = None
    zoom: float = 1.0
    max_iterations: int | None = None
    palette: str = "classic"
    color_density: float = 1.0
    color_offset: float = 0.0
    shading: bool = True
    light_angle: float = 45.0
    supersample: int = 2
    julia_c: complex = complex(-0.8, 0.156)
    power: float = 3.0

    def resolved_iterations(self) -> int:
        if self.max_iterations is not None:
            return int(self.max_iterations)
        return int(300 + 120 * max(0.0, math.log10(max(self.zoom, 1.0))))


def _validate(spec: FractalSpec) -> None:
    if spec.fractal not in FRACTAL_TYPES:
        raise ValueError(f"unknown fractal {spec.fractal!r}; choose from {', '.join(FRACTAL_TYPES)}")
    if spec.palette not in PALETTES:
        raise ValueError(f"unknown palette {spec.palette!r}; choose from {', '.join(PALETTES)}")
    if spec.width < 1 or spec.height < 1 or spec.supersample < 1:
        raise ValueError("width, height and supersample must be >= 1")
    if spec.zoom <= 0:
        raise ValueError("zoom must be > 0")
    if spec.zoom > 1e13:
        raise ValueError("zoom beyond 1e13 exceeds float64 precision")


def _grid(spec: FractalSpec) -> np.ndarray:
    """Complex coordinate per (supersampled) pixel, row 0 at the top."""
    cx0, cy0, half_h = _DEFAULT_VIEWS[spec.fractal]
    cx = cx0 if spec.center_x is None else spec.center_x
    cy = cy0 if spec.center_y is None else spec.center_y
    w, h = spec.width * spec.supersample, spec.height * spec.supersample
    half_h = half_h / spec.zoom
    half_w = half_h * w / h
    xs = cx + (np.arange(w) + 0.5 - w / 2) * (2 * half_w / w)
    ys = cy - (np.arange(h) + 0.5 - h / 2) * (2 * half_h / h)
    if spec.fractal == "burning_ship":
        ys = 2 * cy - ys  # imaginary axis points down so the ship sits upright
    return xs[None, :] + 1j * ys[:, None]


def _in_main_bulbs(c: np.ndarray) -> np.ndarray:
    """Points inside the Mandelbrot cardioid or period-2 bulb (never escape)."""
    x, y = c.real, c.imag
    q = (x - 0.25) ** 2 + y * y
    return (q * (q + (x - 0.25)) <= 0.25 * y * y) | ((x + 1) ** 2 + y * y <= 0.0625)


def _escape_time(spec: FractalSpec, plane: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (smooth iteration count or NaN for interior, unit normal for lighting or NaN)."""
    kind = spec.fractal
    max_iter = spec.resolved_iterations()
    power = 2.0 if kind != "multibrot" else float(spec.power)
    track_deriv = spec.shading and kind in ("mandelbrot", "julia", "multibrot")

    flat = plane.ravel()
    smooth = np.full(flat.shape, np.nan)
    normal = np.full(flat.shape, np.nan + 0j)

    if kind == "julia":
        z = flat.copy()
        c = np.full_like(flat, spec.julia_c)
        dz = np.ones_like(flat)
        idx = np.arange(flat.size)
    else:
        idx = np.arange(flat.size)
        if kind == "mandelbrot":
            idx = idx[~_in_main_bulbs(flat)]
        c = flat[idx]
        z = np.zeros_like(c)
        dz = np.zeros_like(c)

    log_power = math.log(power)
    log_bailout = math.log(_BAILOUT)
    is_mandel_family = kind != "julia"

    for i in range(max_iter):
        if idx.size == 0:
            break
        if kind == "burning_ship":
            z = np.abs(z.real) + 1j * np.abs(z.imag)
            z = z * z + c
        elif kind == "tricorn":
            z = np.conj(z)
            z = z * z + c
        else:
            if track_deriv:
                zp1 = z if power == 2.0 else z ** (power - 1)
                dz = power * zp1 * dz + (1.0 if is_mandel_family else 0.0)
            z = z * z + c if power == 2.0 else z**power + c

        mag2 = z.real * z.real + z.imag * z.imag
        escaped = mag2 > _BAILOUT * _BAILOUT
        if escaped.any():
            ze = z[escaped]
            log_abs = 0.5 * np.log(mag2[escaped])
            # Continuous iteration count, normalized so it is ~independent of the bailout radius.
            smooth[idx[escaped]] = i + 1 - np.log(log_abs / log_bailout) / log_power
            if track_deriv:
                u = ze / dz[escaped]
                normal[idx[escaped]] = u / np.abs(u)
            keep = ~escaped
            idx, z, c = idx[keep], z[keep], c[keep]
            if track_deriv:
                dz = dz[keep]
        # Drop points that blew up numerically without being flagged (inf/nan).
        if i % 32 == 31 and idx.size:
            finite = np.isfinite(z)
            if not finite.all():
                idx, z, c, dz = idx[finite], z[finite], c[finite], dz[finite] if track_deriv else dz

    shape = plane.shape
    return smooth.reshape(shape), normal.reshape(shape)


def _palette_lookup(name: str, t: np.ndarray) -> np.ndarray:
    """Map t (any real; cyclic with period 1) to RGB in [0, 1]."""
    stops = np.asarray(PALETTES[name], dtype=np.float64) / 255.0
    n = len(stops)
    pos = np.mod(t, 1.0) * n
    i0 = np.floor(pos).astype(np.int64) % n
    i1 = (i0 + 1) % n
    f = (pos - np.floor(pos))[..., None]
    f = f * f * (3 - 2 * f)  # smoothstep between stops: softer transitions
    return stops[i0] * (1 - f) + stops[i1] * f


def _color_escape(spec: FractalSpec, smooth: np.ndarray, normal: np.ndarray) -> np.ndarray:
    rgb = np.empty((*smooth.shape, 3))
    outside = np.isfinite(smooth)
    s = np.maximum(smooth[outside], 0.0)
    # sqrt keeps color variation visible near the set at any zoom. Anchoring at the image's
    # lowest escape time puts the far field on the palette's first (dark) stop.
    root = np.sqrt(s)
    t = 0.18 * spec.color_density * (root - (root.min() if root.size else 0.0)) + spec.color_offset
    col = _palette_lookup(spec.palette, t)
    # Gently darken the far field so filaments near the set glow against it.
    if root.size:
        span = max(float(np.percentile(root, 99) - root.min()), 1e-9)
        glow = np.clip((root - root.min()) / span, 0.0, 1.0)
        col = col * (0.45 + 0.55 * np.sqrt(glow))[:, None]

    if spec.shading and spec.fractal in ("mandelbrot", "julia", "multibrot"):
        u = normal[outside]
        ok = np.isfinite(u)
        light = np.exp(1j * math.radians(spec.light_angle))
        height = 1.4
        lam = (u.real * light.real + u.imag * light.imag + height) / (1 + height)
        lam = np.where(ok, np.clip(lam, 0.0, 1.0), 0.75)
        col = col * (0.25 + 0.85 * lam[:, None])

    rgb[outside] = col
    rgb[~outside] = _INTERIOR
    return np.clip(rgb, 0.0, 1.0)


def _render_newton(spec: FractalSpec, plane: np.ndarray) -> np.ndarray:
    """Newton's method on z^3 - 1: color by root reached, shade by speed of convergence."""
    max_iter = min(spec.resolved_iterations(), 100)
    roots = np.exp(2j * np.pi * np.arange(3) / 3)
    z = plane.ravel().copy()
    root_id = np.full(z.shape, -1)
    smooth = np.full(z.shape, float(max_iter))
    idx = np.arange(z.size)
    tol = 1e-6
    for i in range(max_iter):
        if idx.size == 0:
            break
        zz = z[idx]
        with np.errstate(divide="ignore", invalid="ignore"):
            zz = zz - (zz**3 - 1) / (3 * zz * zz)
        z[idx] = zz
        dist = np.abs(zz[:, None] - roots[None, :])
        nearest = dist.argmin(axis=1)
        dmin = dist[np.arange(zz.size), nearest]
        done = dmin < tol
        if done.any():
            hit = idx[done]
            root_id[hit] = nearest[done]
            # Fractional term from the final step size gives smooth shading.
            smooth[hit] = i + np.clip(np.log(tol) / np.log(np.maximum(dmin[done], 1e-300)), 0, 1)
            idx = idx[~done]
    rgb = np.tile(_INTERIOR, (z.size, 1))
    found = root_id >= 0
    sm = smooth[found] - smooth[found].min() if found.any() else smooth[found]
    # Each basin gets its own third of the palette; slower convergence drifts the hue and darkens,
    # which outlines the fractal boundaries between basins.
    base = _palette_lookup(spec.palette, root_id[found] / 3.0 + 0.035 * spec.color_density * sm + spec.color_offset)
    shade = np.exp(-0.22 * spec.color_density * sm)
    rgb[found] = base * (0.08 + 0.92 * shade[:, None])
    return rgb.reshape((*plane.shape, 3))


def render(spec: FractalSpec) -> np.ndarray:
    """Render a fractal to an (height, width, 3) uint8 RGB array."""
    _validate(spec)
    plane = _grid(spec)
    with np.errstate(over="ignore", invalid="ignore"):
        if spec.fractal == "newton":
            rgb = _render_newton(spec, plane)
        else:
            smooth, normal = _escape_time(spec, plane)
            rgb = _color_escape(spec, smooth, normal)
    ss = spec.supersample
    if ss > 1:
        rgb = rgb.reshape(spec.height, ss, spec.width, ss, 3).mean(axis=(1, 3))
    # Mild gamma lift for richer midtones.
    rgb = np.power(np.clip(rgb, 0, 1), 0.9)
    return (rgb * 255 + 0.5).astype(np.uint8)


def zoom_frames(
    spec: FractalSpec, target: tuple[float, float], frames: int = 60, end_zoom: float = 1e4
) -> list[np.ndarray]:
    """Render a smooth exponential zoom from ``spec``'s view toward ``target``."""
    cx0, cy0, _ = _DEFAULT_VIEWS[spec.fractal]
    start = (cx0 if spec.center_x is None else spec.center_x, cy0 if spec.center_y is None else spec.center_y)
    out = []
    for k in range(frames):
        f = k / max(frames - 1, 1)
        zoom = spec.zoom * (end_zoom / spec.zoom) ** f
        # Move the center so the target stays fixed on screen while zooming in.
        a = 1 - spec.zoom / zoom
        center = (start[0] + (target[0] - start[0]) * a, start[1] + (target[1] - start[1]) * a)
        out.append(render(replace(spec, zoom=zoom, center_x=center[0], center_y=center[1])))
    return out


def save_png(image: np.ndarray, path: str | Path) -> Path:
    from PIL import Image

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image, "RGB").save(path, optimize=True)
    return path


def save_gif(frames: list[np.ndarray], path: str | Path, fps: int = 20) -> Path:
    from PIL import Image

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    images = [Image.fromarray(f, "RGB") for f in frames]
    images[0].save(path, save_all=True, append_images=images[1:], duration=int(1000 / fps), loop=0, optimize=True)
    return path


# Curated views. Width/height/supersample come from the defaults and can be overridden.
PRESETS: dict[str, FractalSpec] = {
    "overview": FractalSpec(),
    "seahorse_valley": FractalSpec(
        center_x=-0.7436447860, center_y=0.1318252536, zoom=120, palette="classic", color_density=1.4
    ),
    "elephant_valley": FractalSpec(center_x=0.2925, center_y=0.0149, zoom=90, palette="sunset", color_density=1.3),
    "spiral_galaxy": FractalSpec(
        center_x=-0.761574, center_y=-0.0847596, zoom=1800, palette="cosmic", color_density=1.2
    ),
    "mini_mandelbrot": FractalSpec(center_x=-1.7490, center_y=0.0, zoom=55, palette="ice"),
    "dragon_julia": FractalSpec(fractal="julia", julia_c=complex(-0.8, 0.156), palette="fire", color_density=1.3),
    "dendrite_julia": FractalSpec(fractal="julia", julia_c=complex(0.0, 1.0), palette="aurora", color_density=1.6),
    "rabbit_julia": FractalSpec(fractal="julia", julia_c=complex(-0.123, 0.745), palette="ocean"),
    "spiral_julia": FractalSpec(fractal="julia", julia_c=complex(0.285, 0.01), palette="cosmic", color_density=1.2),
    "burning_ship_armada": FractalSpec(
        fractal="burning_ship", center_x=-1.762, center_y=-0.028, zoom=28, palette="fire", color_density=1.2
    ),
    "tricorn": FractalSpec(fractal="tricorn", palette="cosmic", color_density=1.2),
    "multibrot_3": FractalSpec(fractal="multibrot", power=3, palette="aurora"),
    "newton": FractalSpec(fractal="newton", palette="sunset", zoom=1.4),
}


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m avatarmcp.fractals", description="Render beautiful fractals.")
    p.add_argument("--preset", choices=sorted(PRESETS), help="start from a curated view")
    p.add_argument("--fractal", choices=FRACTAL_TYPES)
    p.add_argument("--palette", choices=sorted(PALETTES))
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--center", type=float, nargs=2, metavar=("X", "Y"))
    p.add_argument("--zoom", type=float)
    p.add_argument("--iterations", type=int)
    p.add_argument("--density", type=float, help="color cycling speed")
    p.add_argument("--offset", type=float, help="palette rotation, 0..1")
    p.add_argument("--julia", type=float, nargs=2, metavar=("RE", "IM"), help="Julia constant c")
    p.add_argument("--power", type=float, help="exponent for multibrot")
    p.add_argument("--supersample", type=int, help="anti-aliasing samples per axis (1 = off)")
    p.add_argument("--no-shading", action="store_true", help="disable relief lighting")
    p.add_argument("-o", "--output", default="fractal.png", help="output .png (or .gif with --animate)")
    p.add_argument("--animate", type=int, metavar="FRAMES", help="render a zoom GIF toward --center/preset center")
    p.add_argument("--end-zoom", type=float, default=1e4, help="final zoom for --animate")
    p.add_argument("--gallery", metavar="DIR", help="render every preset into DIR")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    size = {k: v for k, v in (("width", args.width), ("height", args.height), ("supersample", args.supersample)) if v}

    if args.gallery:
        for name, preset in PRESETS.items():
            path = save_png(render(replace(preset, **size)), Path(args.gallery) / f"{name}.png")
            print(f"wrote {path}")
        return 0

    spec = PRESETS[args.preset] if args.preset else FractalSpec()
    overrides: dict[str, object] = dict(size)
    if args.fractal:
        overrides["fractal"] = args.fractal
    if args.palette:
        overrides["palette"] = args.palette
    if args.center:
        overrides["center_x"], overrides["center_y"] = args.center
    if args.zoom:
        overrides["zoom"] = args.zoom
    if args.iterations:
        overrides["max_iterations"] = args.iterations
    if args.density:
        overrides["color_density"] = args.density
    if args.offset is not None:
        overrides["color_offset"] = args.offset
    if args.julia:
        overrides["julia_c"] = complex(*args.julia)
    if args.power:
        overrides["power"] = args.power
    if args.no_shading:
        overrides["shading"] = False
    spec = replace(spec, **overrides)  # type: ignore[arg-type]

    if args.animate:
        cx0, cy0, _ = _DEFAULT_VIEWS[spec.fractal]
        target = (
            spec.center_x if spec.center_x is not None else cx0,
            spec.center_y if spec.center_y is not None else cy0,
        )
        start = replace(spec, zoom=1.0, center_x=None, center_y=None)
        frames = zoom_frames(start, target, frames=args.animate, end_zoom=args.end_zoom)
        out = args.output if args.output.endswith(".gif") else str(Path(args.output).with_suffix(".gif"))
        print(f"wrote {save_gif(frames, out)}")
        return 0

    print(f"wrote {save_png(render(spec), args.output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
