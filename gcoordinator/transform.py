"""
Transformations of Paths. Each takes a Path or a (nested) list of Paths and
returns new Paths of the same shape; the settings of each Path are kept.
move, rotate and scale also take a Travel (and a Path's travel_path moves with it).

    wall = gc.Transform.move(wall, x=10)
    layer = gc.Transform.rotate(layer, np.pi / 6)
"""

import numpy as np

from gcoordinator import _v0
from gcoordinator.path import Path, Travel


def _with_coords(path, x, y, z):
    """A new Path (or Travel) at the given coordinates, with the settings of path."""
    if isinstance(path, Travel):
        return Travel(x, y, z)
    return Path(x, y, z, **path.settings)


def _map(paths, fn, travel=True):
    """
    Apply fn to every Path (and Travel) of paths, keeping the nesting of the
    lists. A Path's travel_path is transformed with it.
    """
    if isinstance(paths, Travel):
        if not travel:
            raise TypeError("this transform does not take a gc.Travel")
        return fn(paths)
    if isinstance(paths, Path):
        out = fn(paths)
        if travel and paths.travel_path is not None:
            out.travel_path = fn(paths.travel_path)
        return out
    if isinstance(paths, (list, tuple)):
        return [_map(p, fn) for p in paths]
    raise TypeError(f"expected a Path or a list of Paths, got {type(paths).__name__}")


def _rotate_xy(x, y, angle, center):
    cx, cy = center
    c, s = np.cos(angle), np.sin(angle)
    dx, dy = x - cx, y - cy
    return cx + c * dx - s * dy, cy + s * dx + c * dy


def _offset_path(path, distance):
    polygon = path.coords
    closed = np.allclose(polygon[0], polygon[-1])
    n = len(polygon)
    if closed:
        # the normals below point to the right of the direction of travel: outward for a
        # counterclockwise loop. A clockwise loop (negative signed area) is turned around.
        x, y = polygon[:, 0], polygon[:, 1]
        if np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]) < 0:
            distance = -distance
    out_x, out_y = [], []
    for i in range(n):
        if closed:
            p1 = polygon[(i - 1) % (n - 1)]
            p2 = polygon[i % (n - 1)]
            p3 = polygon[(i + 1) % (n - 1)]
        elif i == 0:
            p1, p2, p3 = 2 * polygon[0] - polygon[1], polygon[0], polygon[1]
        elif i == n - 1:
            p1, p2, p3 = polygon[i - 1], polygon[i], 2 * polygon[i] - polygon[i - 1]
        else:
            p1, p2, p3 = polygon[i - 1], polygon[i], polygon[i + 1]
        v1 = p2[:2] - p1[:2]
        v2 = p3[:2] - p2[:2]
        a = np.array([v1[1], -v1[0]]) / np.linalg.norm(v1)
        b = np.array([v2[1], -v2[0]]) / np.linalg.norm(v2)
        # move the vertex along the bisector of the two edge normals, far
        # enough that both edges end up `distance` away
        phi = np.arccos(np.clip(np.dot(a, b), -1, 1))
        length = distance / np.sin((np.pi - phi) / 2)
        normal = (a + b) / np.linalg.norm(a + b)
        point = p2[:2] + length * normal
        out_x.append(point[0])
        out_y.append(point[1])
    return _with_coords(path, out_x, out_y, path.z)


class Transform(metaclass=_v0.RemovedNames):
    """Transformations of Paths (see the module docstring)."""

    @staticmethod
    def move(paths, x=0.0, y=0.0, z=0.0, **rotation):
        """
        Translate.

        Args:
            paths: a Path or (nested) list of Paths.
            x, y, z (float): the translation in mm.

        Returns:
            the moved Path(s), in the same shape as paths.
        """
        if rotation:
            if set(rotation) <= {"roll", "pitch", "yaw"}:
                raise TypeError(_v0.message_text(_v0.MOVE_ROTATION))
            raise TypeError(f"Transform.move() got unexpected keyword arguments: {', '.join(rotation)}")
        return _map(paths, lambda p: _with_coords(p, p.x + x, p.y + y, p.z + z))

    @staticmethod
    def rotate(paths, angle, center=(0.0, 0.0)):
        """
        Rotate around a vertical axis (in the XY plane), counterclockwise.

        Args:
            paths: a Path or (nested) list of Paths.
            angle (float): the angle in radians (positive: counterclockwise).
            center ((float, float)): the XY point to rotate around; default: the origin.

        Returns:
            the rotated Path(s), in the same shape as paths.
        """
        def rotate_path(p):
            x, y = _rotate_xy(p.x, p.y, angle, center)
            return _with_coords(p, x, y, p.z)
        return _map(paths, rotate_path)

    @staticmethod
    def scale(paths, sx, sy=None, sz=1.0, center=(0.0, 0.0)):
        """
        Scale in X, Y (and optionally Z) around a point.

        Args:
            paths: a Path or (nested) list of Paths.
            sx (float): the X scale factor.
            sy (float, optional): the Y scale factor; default: sx.
            sz (float): the Z scale factor; default 1 (the layers stay where they are).
            center ((float, float)): the XY point that stays in place; default: the origin.

        Returns:
            the scaled Path(s), in the same shape as paths.
        """
        sy = sx if sy is None else sy
        cx, cy = center
        return _map(paths, lambda p: _with_coords(p, cx + (p.x - cx) * sx, cy + (p.y - cy) * sy,
                                                  p.z * sz))

    @staticmethod
    def offset(paths, distance):
        """
        Offset each Path in the XY plane by distance (mm). A closed path (its first
        and last points are the same) grows with a positive distance and shrinks
        with a negative one, whichever way its points go. An open path moves to
        the right of its direction of travel with a positive distance.

        Args:
            paths: a Path or (nested) list of Paths.
            distance (float): the offset in mm.

        Returns:
            the offset Path(s), in the same shape as paths.
        """
        return _map(paths, lambda p: _offset_path(p, distance), travel=False)
