"""
Infill of a region bounded by one or more Paths.

The boundary is a Path or a list of Paths. Several Paths make one region by the
even-odd rule: a path inside another one is a hole, a path inside a hole is an
island, separate paths are separate parts.

    infill = gc.Infill.gyroid([outer, hole], spacing=5)

Each method returns a list of Paths in nearest neighbor order. Settings given
as keyword arguments (print_speed=60, ...) are set on every infill Path.

Two kinds of patterns:

  Implicit surface (gyroid, schwartz_p, implicit): the zero contour of
    f(X, Y, z) on a grid over the layer, masked by the boundary.
  Line pattern (line, grid, triangle): families of parallel straight lines
    clipped by the boundary (every infill Path is a 2-point segment).
"""

import numpy as np
from contourpy import contour_generator

from gcoordinator import _v0
from gcoordinator.path import Path, flatten, sort_paths


def _boundary(boundary):
    paths = flatten(boundary)
    if not paths:
        raise ValueError("the infill boundary contains no Path")
    return paths


def _points_in_polygon(polygon_xy, points):
    """Vectorized even-odd ray-casting point-in-polygon test."""
    px, py = points[:, 0][:, np.newaxis], points[:, 1][:, np.newaxis]
    vx, vy = polygon_xy[:, 0][np.newaxis, :], polygon_xy[:, 1][np.newaxis, :]
    vx_next, vy_next = np.roll(vx, -1, axis=1), np.roll(vy, -1, axis=1)
    cond = (vy > py) != (vy_next > py)
    with np.errstate(divide='ignore', invalid='ignore'):
        x_intersect = vx + (py - vy) * (vx_next - vx) / (vy_next - vy)
    crosses = cond & (px < x_intersect)
    return np.count_nonzero(crosses, axis=1) % 2 == 1


def _implicit(boundary, equation, step, settings):
    """Zero contour of equation(X, Y, z) inside the boundary, on a grid of `step` mm."""
    paths = _boundary(boundary)
    all_x = np.concatenate([p.x for p in paths])
    all_y = np.concatenate([p.y for p in paths])
    min_x, max_x = all_x.min(), all_x.max()
    min_y, max_y = all_y.min(), all_y.max()
    x = np.linspace(min_x, max_x, max(2, int((max_x - min_x) / step)))
    y = np.linspace(min_y, max_y, max(2, int((max_y - min_y) / step)))
    X, Y = np.meshgrid(x, y)
    z_height = paths[0].center[2]

    # -1 inside / +1 outside of each path; their product is -1 inside the region
    points = np.column_stack((X.ravel(), Y.ravel()))
    mask = np.ones(X.shape)
    for p in paths:
        inside = _points_in_polygon(np.column_stack([p.x, p.y]), points).reshape(X.shape)
        mask *= np.where(inside, -1.0, 1.0)
    mask[mask == 1] = np.nan

    field = equation(X, Y, z_height) * mask
    infill = [Path(v[:, 0], v[:, 1], np.full(len(v), z_height), **settings)
              for v in contour_generator(x=x, y=y, z=field).lines(0.0)]
    return sort_paths(infill, allow_reverse=True)


def _clip_scanline(y_val, polygons, lo_x, hi_x):
    """(x0, x1) segments of the line y = y_val inside the polygons (even-odd rule)."""
    crossings = []
    for poly in polygons:
        vx, vy = poly[:, 0], poly[:, 1]
        vx_next, vy_next = np.roll(vx, -1), np.roll(vy, -1)
        m = (vy > y_val) != (vy_next > y_val)
        if m.any():
            t = (y_val - vy[m]) / (vy_next[m] - vy[m])
            crossings.extend((vx[m] + t * (vx_next[m] - vx[m])).tolist())
    crossings.sort()
    segments = []
    for i in range(0, len(crossings) - 1, 2):
        x0, x1 = max(crossings[i], lo_x), min(crossings[i + 1], hi_x)
        if x0 < x1:
            segments.append((x0, x1))
    return segments


def _lines(boundary, families, settings):
    """
    Straight lines of each family [(angle, spacing), ...] clipped by the boundary:
    the polygons are rotated by -angle so that the lines are horizontal
    scanlines y = k * spacing, and the segments are rotated back.
    """
    paths = _boundary(boundary)
    polygons = [np.column_stack([p.x, p.y]) for p in paths]
    z_height = float(paths[0].center[2])

    infill = []
    for angle, spacing in families:
        cos_a, sin_a = np.cos(angle), np.sin(angle)
        rotated = [np.column_stack([poly[:, 0] * cos_a + poly[:, 1] * sin_a,
                                    -poly[:, 0] * sin_a + poly[:, 1] * cos_a]) for poly in polygons]
        all_rx = np.concatenate([p[:, 0] for p in rotated])
        all_ry = np.concatenate([p[:, 1] for p in rotated])
        min_rx, max_rx = float(all_rx.min()), float(all_rx.max())
        k0 = int(np.ceil(float(all_ry.min()) / spacing))
        k1 = int(np.floor(float(all_ry.max()) / spacing))
        for k in range(k0, k1 + 1):
            ry = k * spacing
            for rx0, rx1 in _clip_scanline(ry, rotated, min_rx, max_rx):
                infill.append(Path(
                    [rx0 * cos_a - ry * sin_a, rx1 * cos_a - ry * sin_a],
                    [rx0 * sin_a + ry * cos_a, rx1 * sin_a + ry * cos_a],
                    [z_height, z_height],
                    **settings,
                ))
    return sort_paths(infill, allow_reverse=True)


class Infill:
    """
    Infill patterns (see the module docstring).

        infill = gc.Infill.gyroid(wall, spacing=2)
        infill = gc.Infill.line([outer, hole], spacing=2, angle=np.pi / 4)
    """

    @staticmethod
    def gyroid(boundary, spacing=1, iso_level=0, **settings):
        """
        Gyroid (TPMS) infill; the pattern changes with the layer height.

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            spacing (float): spacing of the gyroid surfaces in mm.
            iso_level (float): shifts the surface (between -1 and 1); 0 gives the mid-surface.
            **settings: Path settings for every infill Path (print_speed=60, ...).

        Returns:
            list of Path, in nearest neighbor order.
        """
        spacing = _v0.renamed_kwarg(settings, "infill_distance", "spacing", spacing, "Infill.gyroid()")
        iso_level = _v0.renamed_kwarg(settings, "value", "iso_level", iso_level, "Infill.gyroid()")
        theta = np.pi / 4
        p = np.pi * np.cos(theta) * np.sqrt(2) / spacing

        def equation(X, Y, z):
            rot_x = X * np.cos(theta) + Y * np.sin(theta)
            rot_y = -X * np.sin(theta) + Y * np.cos(theta)
            return (np.sin(rot_x * p) * np.cos(rot_y * p) + np.sin(rot_y * p) * np.cos(z * p)
                    + np.sin(z * p) * np.cos(rot_x * p) - iso_level)
        return _implicit(boundary, equation, 0.4, settings)

    @staticmethod
    def schwartz_p(boundary, spacing=1, iso_level=0, **settings):
        """
        Schwartz P (TPMS) infill; the pattern changes with the layer height.

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            spacing (float): period of the surface in mm.
            iso_level (float): shifts the surface (between -3 and 3); 0 gives the mid-surface.
            **settings: Path settings for every infill Path.

        Returns:
            list of Path, in nearest neighbor order.
        """
        spacing = _v0.renamed_kwarg(settings, "infill_distance", "spacing", spacing, "Infill.schwartz_p()")
        iso_level = _v0.renamed_kwarg(settings, "value", "iso_level", iso_level, "Infill.schwartz_p()")
        p = 2 * np.pi / spacing

        def equation(X, Y, z):
            return np.cos(X * p) + np.cos(Y * p) + np.cos(z * p) - iso_level
        return _implicit(boundary, equation, 0.4, settings)

    @staticmethod
    def implicit(boundary, f=None, grid_step=0.4, **settings):
        """
        Infill along the zero contour of a function of your own.

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            f: f(X, Y, z) -> array of X's shape, where X, Y are meshgrid
                arrays and z is the layer height; the infill follows f = 0.
            grid_step (float): grid step in mm (smaller: finer and slower).
            **settings: Path settings for every infill Path.

        Returns:
            list of Path, in nearest neighbor order.

        Example::

            def lidinoid(X, Y, z):
                p = 2 * np.pi / 3.0
                return (np.sin(2*X*p) * np.cos(Y*p) * np.sin(z*p)
                        + np.sin(2*Y*p) * np.cos(z*p) * np.sin(X*p)
                        + np.sin(2*z*p) * np.cos(X*p) * np.sin(Y*p) - 0.3)

            infill = gc.Infill.implicit(wall, lidinoid, grid_step=0.3)
        """
        f = _v0.renamed_kwarg(settings, "equation_fn", "f", f, "Infill.implicit()")
        grid_step = _v0.renamed_kwarg(settings, "resolution", "grid_step", grid_step, "Infill.implicit()")
        if f is None:
            raise TypeError("Infill.implicit() needs f, the function f(X, Y, z) whose zero contour is followed")
        return _implicit(boundary, f, grid_step, settings)

    @staticmethod
    def custom_implicit(boundary, *args, **kwargs):
        """0.x name of Infill.implicit (warns)."""
        _v0.warn_renamed("Infill.custom_implicit()", "Infill.implicit()", "Infill")
        for old, new in (("equation_fn", "f"), ("resolution", "grid_step")):
            if old in kwargs:
                kwargs[new] = _v0.renamed_kwarg(kwargs, old, new, None, "Infill.implicit()")
        return Infill.implicit(boundary, *args, **kwargs)

    @staticmethod
    def line(boundary, spacing=1, angle=np.pi / 4, **settings):
        """
        Parallel lines.

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            spacing (float): spacing of the lines in mm.
            angle (float): direction of the lines from the X axis, in radians.
            **settings: Path settings for every infill Path.

        Returns:
            list of 2-point Paths, in nearest neighbor order.
        """
        spacing = _v0.renamed_kwarg(settings, "infill_distance", "spacing", spacing, "Infill.line()")
        return _lines(boundary, [(angle, spacing)], settings)

    @staticmethod
    def grid(boundary, spacing=1, **settings):
        """
        Lines along X and along Y.

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            spacing (float): spacing of the lines in mm.
            **settings: Path settings for every infill Path.

        Returns:
            list of 2-point Paths, in nearest neighbor order.
        """
        spacing = _v0.renamed_kwarg(settings, "infill_distance", "spacing", spacing, "Infill.grid()")
        return _lines(boundary, [(0.0, spacing), (np.pi / 2, spacing)], settings)

    @staticmethod
    def triangle(boundary, spacing=1, **settings):
        """
        Lines at 0, 60 and 120 degrees (a triangular grid).

        Args:
            boundary: a Path or list of Paths (the region; inner paths are holes).
            spacing (float): spacing of the lines of each direction in mm.
            **settings: Path settings for every infill Path.

        Returns:
            list of 2-point Paths, in nearest neighbor order.
        """
        d = _v0.renamed_kwarg(settings, "infill_distance", "spacing", spacing, "Infill.triangle()")
        return _lines(boundary, [(0.0, d), (np.pi / 3, d), (2 * np.pi / 3, d)], settings)
