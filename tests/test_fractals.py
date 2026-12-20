"""Tests for the fractal generator."""

from dataclasses import replace

import numpy as np
import pytest

from avatarmcp.fractals import FRACTAL_TYPES, PALETTES, PRESETS, FractalSpec, main, render, save_gif, zoom_frames

SMALL = {"width": 48, "height": 32, "supersample": 1, "max_iterations": 80}


@pytest.mark.parametrize("fractal", FRACTAL_TYPES)
def test_render_shape_and_dtype(fractal: str) -> None:
    img = render(FractalSpec(fractal=fractal, **SMALL))
    assert img.shape == (32, 48, 3)
    assert img.dtype == np.uint8
    assert img.std() > 5, "image should not be a flat color"


@pytest.mark.parametrize("palette", PALETTES)
def test_every_palette_renders(palette: str) -> None:
    assert render(FractalSpec(palette=palette, **SMALL)).shape == (32, 48, 3)


def test_mandelbrot_interior_is_dark_and_exterior_is_not() -> None:
    img = render(
        FractalSpec(width=41, height=41, supersample=1, center_x=-0.5, center_y=0.0, zoom=1.0, max_iterations=200)
    )
    # Center pixel (-0.5, 0) is inside the main cardioid; the corner is far outside.
    assert img[20, 20].max() < 20
    assert img[0, 0].max() > img[20, 20].max()


def test_supersampling_keeps_output_size() -> None:
    img = render(FractalSpec(**{**SMALL, "supersample": 3}))
    assert img.shape == (32, 48, 3)


def test_render_is_deterministic() -> None:
    spec = FractalSpec(fractal="julia", **SMALL)
    assert np.array_equal(render(spec), render(spec))


def test_presets_render() -> None:
    for name, preset in PRESETS.items():
        img = render(replace(preset, width=24, height=16, supersample=1, max_iterations=60))
        assert img.shape == (16, 24, 3), name


@pytest.mark.parametrize(
    "bad",
    [{"fractal": "nope"}, {"palette": "nope"}, {"width": 0}, {"zoom": 0}, {"zoom": 1e14}],
)
def test_invalid_specs_raise(bad: dict) -> None:
    with pytest.raises(ValueError):
        render(FractalSpec(**{**SMALL, **bad}))


def test_zoom_animation_and_files(tmp_path) -> None:
    frames = zoom_frames(FractalSpec(**SMALL), target=(-0.745, 0.113), frames=4, end_zoom=50)
    assert len(frames) == 4
    assert not np.array_equal(frames[0], frames[-1])
    gif = save_gif(frames, tmp_path / "zoom.gif")
    assert gif.stat().st_size > 0

    png = tmp_path / "cli.png"
    assert (
        main(["--preset", "dragon_julia", "--width", "40", "--height", "30", "--supersample", "1", "-o", str(png)]) == 0
    )
    assert png.read_bytes().startswith(b"\x89PNG")
