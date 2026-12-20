"""
PNG images of the printed paths, without a viewer: to check the shape (coding
agents can look at them), and the preview images of .gcode.3mf files.

    gc.save_image(paths, "check.png")                 # from the front and above, like gc.preview()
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


def _camera(view):
    """(right, down, toward): unit vectors of the image's right and down and of the direction to the camera."""
    if view == "top":
        return np.array([1.0, 0, 0]), np.array([0, -1.0, 0]), np.array([0, 0, 1.0])
    if view == "front":                     # looking from -y toward +y
        return np.array([1.0, 0, 0]), np.array([0, 0, -1.0]), np.array([0, -1.0, 0])
    if view == "side":                      # looking from +x toward -x
        return np.array([0, 1.0, 0]), np.array([0, 0, -1.0]), np.array([1.0, 0, 0])
    # the direction the 3D preview starts from: in front, a little to the right, 33 degrees above
    toward = np.array([50.0, -180.0, 120.0])
    toward /= np.linalg.norm(toward)
    right = np.cross(-toward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    return right, -np.cross(right, -toward), toward


# the lights of the 3D preview (a three.js MeshPhongMaterial, flat shaded, shininess 60)
AMBIENT = 0.15
LIGHTS = [(np.array([1.0, -1.0, 2.0]) / math.sqrt(6), 1.2),
          (np.array([-1.0, 1.0, -1.0]) / math.sqrt(3), 0.5)]
SHININESS = 60.0
SPECULAR = (17 / 255) ** 2.2                # the material's specular color, 0x111111, made linear


def _to_linear(c):
    c = np.asarray(c, dtype=float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return 255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def _shade(normal, color, toward):
    """(n, 3) linear colors of faces with these unit normals, lit as in the 3D preview."""
    diffuse = np.full(len(normal), AMBIENT)
    specular = np.zeros(len(normal))
    for direction, intensity in LIGHTS:
        dot_nl = np.clip(normal @ direction, 0.0, None)
        diffuse += intensity * dot_nl
        half = (direction + toward) / np.linalg.norm(direction + toward)
        dot_nh = np.clip(normal @ half, 0.0, None)
        dot_vh = max(float(toward @ half), 0.0)
        fresnel = 2 ** ((-5.55473 * dot_vh - 6.98316) * dot_vh)
        f = SPECULAR * (1 - fresnel) + fresnel
        specular += intensity * dot_nl * f * 0.25 * (SHININESS * 0.5 + 1) * dot_nh ** SHININESS / math.pi
    return diffuse[:, None] * _to_linear(color)[None, :] / math.pi + specular[:, None]


def _tubes(x, y, z, starts, seg, half_width, half_height):
    """
    Triangles (m, 3, 3) and their outward unit normals (m, 3) of the segments seg
    (a segment ends at each of its points) drawn as the 3D preview draws them: a tube
    with a diamond cross-section, half_width to each side and half_height up and down.
    """
    p = np.column_stack([x, y, z])
    n = len(p)
    first = np.zeros(n, dtype=bool)
    first[starts] = True
    last = np.roll(first, -1)
    last[-1] = True
    i = np.arange(n)
    d = p[np.where(last, i, i + 1).clip(max=n - 1)] - p[np.where(first, i, i - 1)]
    d[(d ** 2).sum(axis=1) < 1e-20] = [1.0, 0, 0]
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    right = np.cross([0, 0, 1.0], d)
    flat = (right ** 2).sum(axis=1) < 1e-10           # a vertical line
    right[flat] = np.cross([1.0, 0, 0], d[flat])
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    up = np.cross(d, right)
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    corners = np.stack([p + right * half_width, p + up * half_height,
                        p - right * half_width, p - up * half_height], axis=1)   # (n, 4, 3)
    a, b = seg - 1, seg
    tris = []
    for c in range(4):
        c1 = (c + 1) % 4
        tris.append(np.stack([corners[a, c], corners[a, c1], corners[b, c1]], axis=1))
        tris.append(np.stack([corners[a, c], corners[b, c1], corners[b, c]], axis=1))
    tris = np.concatenate(tris)
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(normal, axis=1)
    ok = length > 1e-12
    tris, normal = tris[ok], normal[ok] / length[ok, None]
    middle = np.tile((p[a] + p[b]) / 2, (8, 1))[ok]
    outward = ((tris.mean(axis=1) - middle) * normal).sum(axis=1) >= 0
    normal[~outward] *= -1
    return tris, normal


def _rasterize(tri, depth, size):
    """
    (pixel index, triangle index) of the pixels whose centers each triangle covers,
    keeping the nearest triangle (larger depth) of each pixel: a depth buffer.
    tri: (m, 3, 2) in pixels, depth: (m, 3).
    """
    lo = np.ceil(tri.min(axis=1) - 0.5).astype(int).clip(0, size - 1)
    hi = np.floor(tri.max(axis=1) - 0.5).astype(int).clip(-1, size - 1)
    w = hi[:, 0] - lo[:, 0] + 1
    h = hi[:, 1] - lo[:, 1] + 1
    count = np.where((w > 0) & (h > 0), w * h, 0)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    count[np.abs(area) < 1e-12] = 0
    best_depth = np.full(size * size, -np.inf)
    best_tri = np.full(size * size, -1)
    order = np.flatnonzero(count)
    ends = np.cumsum(count[order])
    chunk = 4_000_000
    begin = 0
    while begin < len(order):
        stop = int(np.searchsorted(ends, ends[begin] - count[order[begin]] + chunk, side="right"))
        part = order[begin:max(stop, begin + 1)]
        begin = max(stop, begin + 1)
        k = count[part]
        t = np.repeat(part, k)
        local = np.arange(k.sum()) - np.repeat(np.cumsum(k) - k, k)
        px = lo[t, 0] + local % w[t]
        py = lo[t, 1] + local // w[t]
        qx, qy = px + 0.5, py + 0.5

        def edge(p0, p1):
            return (p1[t, 0] - p0[t, 0]) * (qy - p0[t, 1]) - (p1[t, 1] - p0[t, 1]) * (qx - p0[t, 0])

        w0, w1, w2 = edge(b, c) / area[t], edge(c, a) / area[t], edge(a, b) / area[t]
        inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        t, px, py = t[inside], px[inside], py[inside]
        dz = w0[inside] * depth[t, 0] + w1[inside] * depth[t, 1] + w2[inside] * depth[t, 2]
        pix = py * size + px
        s = np.lexsort((-dz, pix))                    # by pixel, the nearest first
        pix, dz, t = pix[s], dz[s], t[s]
        one = np.ones(len(pix), dtype=bool)
        one[1:] = pix[1:] != pix[:-1]
        pix, dz, t = pix[one], dz[one], t[one]
        nearer = dz > best_depth[pix]
        best_depth[pix[nearer]] = dz[nearer]
        best_tri[pix[nearer]] = t[nearer]
    drawn = np.flatnonzero(best_tri >= 0)
    return drawn, best_tri[drawn]


def grid_step(span) -> float:
    """The grid spacing (mm) for a drawing spanning span mm."""
    return 1.0 if span <= 20 else 10.0 if span <= 200 else 50.0


SUPERSAMPLE = 2                             # drawn this many times larger, then averaged: smooth edges


def render(paths, size, color="#F2754E", view="iso", line_width=0.4, background=None,
           z_range=None, grid=False):
    """
    (size x size x 4 uint8 RGBA array, grid step in mm or None, mm per pixel) of the paths,
    drawn as the 3D preview draws them: each line a tube with a diamond cross-section,
    line_width wide and half as high, flat shaded under the preview's lights.
    background: None (transparent) or '#RRGGBB'. z_range: (low, high)
    to draw only the segments between these heights. grid: lines every
    grid_step() mm (not in the "iso" view), and the bed (z = 0) in "front" / "side".
    """
    if view not in VIEWS:
        raise ValueError(f"view must be one of {', '.join(VIEWS)}, got {view!r}")
    x = np.concatenate([p.x for p in paths]).astype(float)
    y = np.concatenate([p.y for p in paths]).astype(float)
    zz = np.concatenate([p.z for p in paths]).astype(float)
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
    right, down, toward = _camera(view)
    pts = np.column_stack([x, y, zz])
    u, v = pts @ right, pts @ down
    seg = np.flatnonzero(keep)
    used = np.unique(np.concatenate([seg, seg - 1]))
    umin, umax, vmin, vmax = u[used].min(), u[used].max(), v[used].min(), v[used].max()
    if grid and view in ("front", "side"):
        vmax = max(vmax, 0.0)                 # show the bed
    span = max(umax - umin, vmax - vmin, 1e-9)
    big = size * SUPERSAMPLE
    scale = (big * 0.9) / span                # supersampled pixels per mm
    cu, cv = (umin + umax) / 2, (vmin + vmax) / 2

    def px(a, c):
        return (a - c) * scale + big / 2

    rgb = np.zeros((big, big, 3))             # linear colors, premultiplied by alpha
    alpha = np.zeros((big, big))
    if background is not None:
        rgb[:] = _to_linear(_hex_color(background, default=None))
        alpha[:] = 1.0
    step = None
    if grid and view != "iso":
        step = grid_step(span)
        back = _hex_color(background, default=None) if background is not None else np.full(3, 30.0)
        toward_ink = 0.0 if back.mean() > 128 else 255.0          # dark lines on a light background
        line = _to_linear(back + (toward_ink - back) * 0.12)
        bed = _to_linear(back + (toward_ink - back) * 0.45)
        bar = SUPERSAMPLE                     # one pixel wide in the image
        for k in np.arange(math.ceil((cu - big / 2 / scale) / step), (cu + big / 2 / scale) / step + 1):
            col = int(px(k * step, cu))
            if 0 <= col < big:
                rgb[:, col:col + bar], alpha[:, col:col + bar] = line, 1.0
        for k in np.arange(math.ceil((cv - big / 2 / scale) / step), (cv + big / 2 / scale) / step + 1):
            row = int(px(k * step, cv))
            if 0 <= row < big:
                rgb[row:row + bar, :], alpha[row:row + bar, :] = line, 1.0
        if view in ("front", "side"):
            row = int(px(0.0, cv))
            rgb[max(0, row):min(big, row + 2 * bar), :] = bed
            alpha[max(0, row):min(big, row + 2 * bar), :] = 1.0

    # at least about a pixel wide, or a small image of a large print loses its lines
    half_width = max(line_width / 2, 0.75 * SUPERSAMPLE / scale)
    tris, normal = _tubes(x, y, zz, starts, seg, half_width, half_width / 2)
    front = normal @ toward > 0               # the faces turned to the camera
    tris, normal = tris[front], normal[front]
    screen = np.stack([px(tris @ right, cu), px(tris @ down, cv)], axis=-1)
    pix, tri = _rasterize(screen, tris @ toward, big)
    color_lin = _shade(normal, _hex_color(color), toward)
    rgb.reshape(-1, 3)[pix] = color_lin[tri]
    alpha.reshape(-1)[pix] = 1.0

    s = SUPERSAMPLE
    rgb = rgb.reshape(size, s, size, s, 3).mean(axis=(1, 3))
    alpha = alpha.reshape(size, s, size, s).mean(axis=(1, 3))
    img = np.zeros((size, size, 4), dtype=np.uint8)
    seen = alpha > 0
    img[seen, :3] = np.round(_to_srgb(rgb[seen] / alpha[seen, None])).astype(np.uint8)
    img[:, :, 3] = np.round(alpha * 255).astype(np.uint8)
    return img, step, SUPERSAMPLE / scale


def preview_png(paths, size, color="#F2754E", view="iso", line_width=0.4) -> bytes:
    """A size x size PNG of the printed paths on a transparent background."""
    return _png(render(paths, size, color, view, line_width)[0])


def save_image(paths, file_path, *, view="iso", size=800, z_range=None, color="#FFFFFF",
               background="#1E1E1E", grid=True) -> dict:
    """
    Save a PNG image of the printed lines, to check the shape without a viewer
    (a coding agent can open the file and look at it).

    Args:
        paths: a Path, a (nested) list of Paths, or a GCode (its paths).
        file_path (str): the .png file to write.
        view (str): "iso" (from the front, a little to the right, and above:
            where the 3D preview starts), "top" (from above:
            x right, y up), "front" (from -y: x right, z up) or "side" (from +x:
            y right, z up).
        size (int): width and height in pixels.
        z_range (tuple, optional): (low, high): only the lines between these heights,
            e.g. one layer: view="top", z_range=(1.0, 1.2).
        color (str): '#RRGGBB' of the lines. They are drawn as the 3D preview
            (gc.preview()) draws them, under its lights, and in its colors by default.
        background (str or None): '#RRGGBB', or None for transparent.
        grid (bool): grid lines in the top / front / side views, every 1 mm
            (drawing up to 20 mm wide), 10 mm (up to 200 mm) or 50 mm, and the
            bed (z = 0) as a stronger line in the front / side views.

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
