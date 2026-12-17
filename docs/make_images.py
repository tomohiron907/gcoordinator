"""
Draw the images of the documentation with gc.save_image().

Run from the repository root after changing an example:
    uv run python docs/make_images.py
"""

import os

import numpy as np

import gcoordinator as gc

OUT = os.path.join(os.path.dirname(__file__), "_static", "images")
SIZE = 500


def save(paths, name, **kwargs):
    gc.save_image(paths, os.path.join(OUT, name), size=kwargs.pop("size", SIZE), **kwargs)


def ring_with_hole(layers=40):
    paths = []
    t = np.linspace(0, 2 * np.pi, 100)
    for layer in range(layers):
        z = np.full_like(t, (layer + 1) * 0.2)
        outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)
        hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)
        paths += [outer, hole]
        paths.append(gc.Infill.gyroid([outer, hole], spacing=5))
    return paths


def first_print():
    paths = ring_with_hole()
    save(paths, "first_print_iso.png")
    save(paths, "first_print_top.png", view="top")


def infill():
    t = np.linspace(0, 2 * np.pi, 100)
    z = np.full_like(t, 0.2)
    outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z)
    hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z)
    region = [gc.Transform.offset(outer, -0.4), gc.Transform.offset(hole, 0.4)]
    patterns = {
        "line": gc.Infill.line(region, spacing=3),
        "grid": gc.Infill.grid(region, spacing=4),
        "triangle": gc.Infill.triangle(region, spacing=6),
        "gyroid": gc.Infill.gyroid(region, spacing=5),
        "schwartz_p": gc.Infill.schwartz_p(region, spacing=8),
        "implicit": gc.Infill.implicit(region, lambda X, Y, z: np.sin(X / 2) - Y / 8, grid_step=0.3),
    }
    for name, lines in patterns.items():
        save([outer, hole, lines], f"infill_{name}.png", view="top", size=300, grid=False)


def transform():
    x = np.array([0, 10, 10, 0, 0], dtype=float)
    y = np.array([0, 0, 10, 10, 0], dtype=float)
    square = gc.Path(x, y, np.full(5, 0.2))
    shapes = [square,
              gc.Transform.move(square, x=15),
              gc.Transform.rotate(gc.Transform.move(square, x=30), np.pi / 6, center=(35, 5)),
              gc.Transform.scale(gc.Transform.move(square, x=45), 0.5, center=(45, 0)),
              gc.Transform.offset(gc.Transform.move(square, x=60), 1),
              gc.Transform.move(square, x=60)]
    save(shapes, "transform.png", view="top", size=600)


def vase():
    paths = []
    t = np.linspace(0, 2 * np.pi, 200)
    for layer in range(150):
        z = (layer + 1) * 0.2
        r = 18 + 6 * np.sin(z / 6) + 1.2 * np.sin(6 * t + z / 4)
        paths.append(gc.Path(r * np.cos(t), r * np.sin(t), np.full_like(t, z)))
    return paths


def checking():
    paths = vase()
    for view in ("iso", "top", "front"):
        save(paths, f"check_{view}.png", view=view)
    save(ring_with_hole(), "check_layer.png", view="top", z_range=(0.4, 0.4))


def non_planar():
    paths = []
    x = np.linspace(-20, 20, 200)
    for layer in range(15):
        for y in np.arange(-15, 15.01, 0.4):
            z = 0.2 * (layer + 1) + 0.1 * layer * (1 + np.sin(x / 4 + y / 8))
            if layer % 2:
                paths.append(gc.Path(x[::-1], np.full_like(x, y), z[::-1]))
            else:
                paths.append(gc.Path(x, np.full_like(x, y), z))
    save(paths, "non_planar.png")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for draw in (first_print, infill, transform, checking, non_planar):
        draw()
        print("drew", draw.__name__)
