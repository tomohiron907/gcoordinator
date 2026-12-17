"""
PNG images of the printed paths, without a viewer: to check the shape (coding
agents can look at them), and the preview images of .gcode.3mf files.

    gc.save_image(paths, "check.png")                 # from the front right and above
    gc.save_image(paths, "top.png", view="top")       # from above, with a grid
    gc.save_image(paths, "layer.png", view="top", z_range=(1.0, 1.2))   # only these heights
"""

import math
import struct
import zlib

import numpy as np

VIEWS = ("iso", "top", "front", "side")


def _png(rgba) -> bytes:
    """PNG file of an (h, w, 4) uint8 array."""
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _hex_color(color, default=(242.0, 117.0, 78.0)):
    c = str(color).lstrip("#")
    try:
        if len(c) != 6:
            raise ValueError
        return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)
    except ValueError:
        if default is None:
            raise ValueError(f"a color is '#RRGGBB', got {color!r}") from None
        return np.array(default)


def _project(x, y, z, view):
    """(u, v, depth): image right, image down, and what is drawn over what (larger: in front)."""
    if view == "top":
        return x, -y, z
    if view == "front":                     # looking from -y toward +y
        return x, -z, -y
    if view == "side":                      # looking from +x toward -x
        return y, -z, x
    # from the front right (azimuth 45 degrees), 30 degrees above: an orthographic camera
    c = s = math.cos(math.radians(45))
    se, ce = math.sin(math.radians(30)), math.cos(math.radians(30))
    away = s * x + c * y                    # horizontal distance away from the viewer
    return c * x - s * y, -(away * se + z * ce), z * se - away * ce


LIGHT = np.array([-0.45, -0.6, 1.0]) / np.linalg.norm([-0.45, -0.6, 1.0])   # from the upper left, in front


def _shift(a, dy, dx, fill):
    """a moved by (dy, dx) pixels: out[y, x] = a[y - dy, x - dx]."""
    out = np.full_like(a, fill)
    h, w = a.shape
    out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = \
        a[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)]
    return out


def _lighting(depth, drawn, width):
    """
    Brightness (0..1) of each pixel lit by LIGHT, from the surface the drawn
    pixels' depth makes (in pixels, larger: nearer). The depth is smoothed over
    the layer lines but not across an edge (a step in depth, as from the rim of
    a vase to the wall behind it), and its slope is taken over a line width.
    """
    edge = 2.0 * width                      # a larger step between neighbors is an edge
    d = np.where(drawn, depth, np.nan)
    for _ in range(max(4, 3 * width)):      # smooth within each surface
        total, count = np.zeros_like(d), np.zeros_like(d)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nb = _shift(d, dy, dx, np.nan)
                same = np.abs(nb - d) < edge
                total += np.where(same, nb, 0.0)
                count += same
        d = np.where(drawn, total / np.maximum(count, 1), np.nan)

    def slope(axis):
        k = max(1, 2 * width)
        fwd = _shift(d, *((-k, 0) if axis == 0 else (0, -k)), np.nan)    # the pixel k further
        back = _shift(d, *((k, 0) if axis == 0 else (0, k)), np.nan)
        ok_f = np.abs(fwd - d) < edge * k
        ok_b = np.abs(back - d) < edge * k
        g = np.where(ok_f & ok_b, (fwd - back) / (2 * k),
                     np.where(ok_f, (fwd - d) / k, np.where(ok_b, (d - back) / k, 0.0)))
        return np.nan_to_num(g)

    gy, gx = slope(0), slope(1)
    # surface normal (u right, v down, toward the viewer): depth grows toward the viewer
    n = np.stack([-gx, -gy, np.ones_like(gx)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return 0.35 + 0.65 * np.clip(n @ LIGHT, 0.0, 1.0)


def grid_step(span) -> float:
    """The grid spacing (mm) for a drawing spanning span mm."""
    return 1.0 if span <= 20 else 10.0 if span <= 200 else 50.0


def render(paths, size, color="#F2754E", view="iso", line_width=0.4, background=None,
           z_range=None, grid=False):
    """
    (size x size x 4 uint8 RGBA array, grid step in mm or None, mm per pixel) of the paths,
    lit from the upper left so the shape of the surface shows. background: None (transparent) or '#RRGGBB'. z_range: (low, high)
    to draw only the segments between these heights. grid: lines every
    grid_step() mm (not in the "iso" view), and the bed (z = 0) in "front" / "side".
    """
    if view not in VIEWS:
        raise ValueError(f"view must be one of {', '.join(VIEWS)}, got {view!r}")
    x = np.concatenate([p.x for p in paths])
    y = np.concatenate([p.y for p in paths])
    zz = np.concatenate([p.z for p in paths])
    starts = np.cumsum([0] + [len(p.x) for p in paths])[:-1]
    keep = np.ones(len(x), dtype=bool)
    keep[starts] = False                      # a segment ends at every point but the first of a path
    if z_range is not None:
        try:
            lo, hi = (float(v) for v in z_range)
        except (TypeError, ValueError):
            raise ValueError(f"z_range is (low, high) in mm, e.g. (1.0, 1.2), got {z_range!r}") from None
        inside = (zz >= lo - 1e-9) & (zz <= hi + 1e-9)
        keep &= inside & np.roll(inside, 1)
        if not keep.any():
            raise ValueError(f"no line is between z {lo:g} and {hi:g} "
                             f"(the paths go from z {zz.min():g} to {zz.max():g})")
    u, v, depth = _project(x, y, zz, view)
    seg = np.flatnonzero(keep)
    used = np.unique(np.concatenate([seg, seg - 1]))
    umin, umax, vmin, vmax = u[used].min(), u[used].max(), v[used].min(), v[used].max()
    if grid and view in ("front", "side"):
        vmax = max(vmax, 0.0)                 # show the bed
    span = max(umax - umin, vmax - vmin, 1e-9)
    scale = (size * 0.9) / span
    cu, cv = (umin + umax) / 2, (vmin + vmax) / 2

    def px(a, c):
        return ((a - c) * scale + size / 2)

    img = np.zeros((size, size, 4), dtype=np.uint8)
    if background is not None:
        img[:, :, :3] = _hex_color(background, default=None).astype(np.uint8)
        img[:, :, 3] = 255
    step = None
    if grid and view != "iso":
        step = grid_step(span)
        line = np.array([215, 215, 215, 255], dtype=np.uint8)
        for k in np.arange(math.ceil((cu - size / 2 / scale) / step), (cu + size / 2 / scale) / step + 1):
            col = int(px(k * step, cu))
            if 0 <= col < size:
                img[:, col] = line
        for k in np.arange(math.ceil((cv - size / 2 / scale) / step), (cv + size / 2 / scale) / step + 1):
            row = int(px(k * step, cv))
            if 0 <= row < size:
                img[row, :] = line
        if view in ("front", "side"):
            row = int(px(0.0, cv))
            img[max(0, row):min(size, row + 2), :] = np.array([120, 120, 120, 255], dtype=np.uint8)

    # samples along each segment, about a pixel apart
    du, dv = (u[seg] - u[seg - 1]) * scale, (v[seg] - v[seg - 1]) * scale
    n = np.maximum(1, np.ceil(np.hypot(du, dv)).astype(int))
    idx = np.repeat(seg, n)
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + 1) / np.repeat(n, n)
    su = u[idx - 1] + (u[idx] - u[idx - 1]) * t
    sv = v[idx - 1] + (v[idx] - v[idx - 1]) * t
    sd = depth[idx - 1] + (depth[idx] - depth[idx - 1]) * t
    sz = zz[idx - 1] + (zz[idx] - zz[idx - 1]) * t
    pu = px(su, cu).astype(int).clip(0, size - 1)
    pv = px(sv, cv).astype(int).clip(0, size - 1)
    zlo, zhi = zz[used].min(), zz[used].max()
    zr = (sz - zlo) / (zhi - zlo) if zhi - zlo > 1e-6 else np.ones_like(sz)   # one height: full color
    sd = sd * scale                           # depth in pixels, like u and v
    width = max(1, int(round(line_width * scale)))
    brush = range(-(width // 2), width - width // 2)
    # lines as wide as the nozzle: each pixel shows the nearest line over it (a depth buffer)
    depth_px = np.full((size, size), -np.inf)
    for dy in brush:
        for dx in brush:
            np.maximum.at(depth_px, ((pv + dy).clip(0, size - 1), (pu + dx).clip(0, size - 1)), sd)
    drawn = np.isfinite(depth_px)
    height = np.zeros((size, size))          # height of the nearest line (0 lowest .. 1 highest)
    for dy in brush:
        for dx in brush:
            yy, xx = (pv + dy).clip(0, size - 1), (pu + dx).clip(0, size - 1)
            front = sd >= depth_px[yy, xx]
            height[yy[front], xx[front]] = zr[front]
    light = _lighting(depth_px, drawn, width)
    shade = (light * (0.8 + 0.2 * height))[..., None] * _hex_color(color)[None, None, :]
    img[drawn, :3] = shade[drawn].clip(0, 255).astype(np.uint8)
    img[drawn, 3] = 255
    return img, step, 1 / scale


def preview_png(paths, size, color="#F2754E", view="iso", line_width=0.4) -> bytes:
    """A size x size PNG of the printed paths on a transparent background."""
    return _png(render(paths, size, color, view, line_width)[0])


def save_image(paths, file_path, *, view="iso", size=800, z_range=None, color="#F2754E",
               background="#FFFFFF", grid=True) -> dict:
    """
    Save a PNG image of the printed lines, to check the shape without a viewer
    (a coding agent can open the file and look at it).

    Args:
        paths: a Path, a (nested) list of Paths, or a GCode (its paths).
        file_path (str): the .png file to write.
        view (str): "iso" (from the front right and above), "top" (from above:
            x right, y up), "front" (from -y: x right, z up) or "side" (from +x:
            y right, z up).
        size (int): width and height in pixels.
        z_range (tuple, optional): (low, high): only the lines between these heights,
            e.g. one layer: view="top", z_range=(1.0, 1.2).
        color (str): '#RRGGBB' of the lines (lit from the upper left, a little darker lower down).
        background (str or None): '#RRGGBB', or None for transparent.
        grid (bool): grid lines in the top / front / side views, every 1 mm
            (drawing up to 20 mm wide), 10 mm (up to 200 mm) or 50 mm, and the
            bed (z = 0) as a darker line in the front / side views.

    Returns:
        dict: {"file", "view", "mm_per_pixel", "grid_mm" (None without a grid)}.
    """
    from gcoordinator.path import flatten
    from gcoordinator.gcode import GCode
    if isinstance(paths, GCode):
        nozzle = paths.resolved.values["nozzle_diameter"]
        paths = paths.paths
    else:
        paths = flatten(paths)
        nozzle = 0.4
    if not paths:
        raise ValueError("paths contains no Path")
    if not str(file_path).lower().endswith(".png"):
        raise ValueError(f"save_image writes a PNG: the file name must end in .png, got {file_path!r}")
    size = int(size)
    if size < 16:
        raise ValueError(f"size must be at least 16 pixels, got {size}")
    img, step, mm_per_pixel = render(paths, size, color, view, nozzle, background, z_range, grid)
    with open(file_path, "wb") as f:
        f.write(_png(img))
    return {"file": str(file_path), "view": view, "grid_mm": step,
            "mm_per_pixel": round(mm_per_pixel, 4)}
