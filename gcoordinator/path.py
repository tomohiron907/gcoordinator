"""
Path: a polyline in 3D space, printed from its first point to its last.

    wall = gc.Path(x, y, z, print_speed=30)

Settings given to a Path override, for that path only, the settings in effect
(the printer and filament presets, then the settings). gc.GCode fills in the
ones a Path does not give.
"""

import difflib

import numpy as np

from gcoordinator import _v0
from gcoordinator.settings import OBJECT_VALUES, PATH_SETTINGS, SettingsError, check_value

# settings that also take one value per point (segment i, from point i to
# point i + 1, uses value i; the last value is not used)
PER_POINT_SETTINGS = ("print_speed", "extrusion_multiplier", "layer_height")

# Path settings that have no default: the travel after the path goes through
# these points, given as a Travel or (x, y, z) sequences
PATH_ONLY_SETTINGS = ("travel_path",)

_ALL_SETTINGS = PATH_SETTINGS + PATH_ONLY_SETTINGS
_COORDS = ("x", "y", "z")


class Path:
    """
    A polyline in 3D space, printed from its first point to its last.

    Args:
        x, y, z: coordinates of the points (sequences of the same length, at
            least 2 points), in mm, relative to the origin (the bed center by
            default).
        **settings: settings for this path only, e.g. print_speed=30.
            Known names: see gc.Path.SETTINGS. print_speed,
            extrusion_multiplier and layer_height also take one value per
            point (layer_height: the thickness of the line, for layers that
            are not flat or not evenly spaced). travel_path
            gives the route of the travel after this path: a gc.Travel (or
            (x, y, z) sequences).

    Settings can also be set and read as attributes (wall.print_speed = 30);
    a setting the path does not give reads None. path.settings holds the
    settings the path gives.

    Attributes:
        coords: (n, 3) array of the points.
        start, end: the first and the last point ((3,) arrays).
        center: the mean of the points.
    """

    SETTINGS = _ALL_SETTINGS

    def __init__(self, x, y, z, **settings):
        coords = [np.array(v, dtype=float) for v in (x, y, z)]
        for name, v in zip(_COORDS, coords):
            if v.ndim != 1:
                raise ValueError(f"Path {name} must be a 1-D sequence of numbers, got shape {v.shape}")
        lengths = [len(v) for v in coords]
        if len(set(lengths)) != 1:
            raise ValueError(f"Path x, y and z must have the same length, got {lengths[0]}, "
                             f"{lengths[1]} and {lengths[2]}")
        if lengths[0] < 2:
            raise ValueError(f"a Path needs at least 2 points, got {lengths[0]}")
        for name, v in zip(_COORDS, coords):
            object.__setattr__(self, name, v)
        object.__setattr__(self, "settings", {})
        for key, value in settings.items():
            setattr(self, key, value)

    # -- coordinates ------------------------------------------------------

    @property
    def coords(self):
        return np.column_stack([self.x, self.y, self.z])

    @property
    def start(self):
        return np.array([self.x[0], self.y[0], self.z[0]])

    @property
    def end(self):
        return np.array([self.x[-1], self.y[-1], self.z[-1]])

    @property
    def start_coord(self):
        _v0.warn_renamed("start_coord", "start", "Path", stacklevel=3)
        return self.start

    @property
    def end_coord(self):
        _v0.warn_renamed("end_coord", "end", "Path", stacklevel=3)
        return self.end

    @property
    def center(self):
        return np.array([np.mean(self.x), np.mean(self.y), np.mean(self.z)])

    def __len__(self):
        return len(self.x)

    # -- settings ---------------------------------------------------------

    def __setattr__(self, name, value):
        if name in _COORDS:
            object.__setattr__(self, name, np.array(value, dtype=float))
        elif name in _ALL_SETTINGS:
            if value is None:
                self.settings.pop(name, None)
            else:
                self.settings[name] = _check_setting(name, value, len(self.x))
        else:
            raise AttributeError(_unknown_setting_message(name))

    def __getattr__(self, name):
        # only called when the normal lookup fails: settings the path does not give
        if name in _ALL_SETTINGS:
            return self.__dict__.get("settings", {}).get(name)
        _v0.raise_if_removed("Path", name)
        raise AttributeError(f"'Path' object has no attribute '{name}'")

    def __repr__(self):
        extra = "".join(f", {k}={v!r}" for k, v in self.settings.items())
        return f"Path({len(self.x)} points{extra})"


def _unknown_setting_message(name):
    old = _v0.message("Path", name)
    if old:
        return old
    if name in OBJECT_VALUES:
        where = {
            "nozzle_diameter": "it comes from the printer (machine)",
            "filament_diameter": "set it in the settings (filament_diameter)",
            "x_origin": "set the origin in the settings (origin=[x, y])",
            "y_origin": "set the origin in the settings (origin=[x, y])",
        }[name]
        return f"'{name}' is the same for the whole object and cannot be set on a Path: {where}"
    msg = f"unknown Path setting '{name}'"
    hint = difflib.get_close_matches(name, _ALL_SETTINGS, n=1)
    if hint:
        msg += f" (did you mean '{hint[0]}'?)"
    return msg + ". Path settings: " + ", ".join(_ALL_SETTINGS)


class Travel:
    """
    The route of a travel: points the nozzle moves through without printing.
    Set it as the travel_path of a Path; the travel after that Path goes
    through these points, then to the start of the next Path::

        lift = gc.Travel([0, 0], [30, 30], [5, 10])
        wall.travel_path = lift

    Args:
        x, y, z: coordinates of the points (sequences of the same length, at
            least 1 point), in mm, like a Path's. The heights are used as they
            are: no z hop is added on a travel with a travel_path.

    gc.Transform's move, rotate and scale take Travels too. A Travel is not
    printed: it does not go in the list of Paths.
    """

    __slots__ = ("x", "y", "z")

    def __init__(self, x, y, z):
        coords = []
        for name, v in zip(_COORDS, (x, y, z)):
            try:
                arr = np.atleast_1d(np.array(v, dtype=float))
            except (TypeError, ValueError):
                raise ValueError(f"Travel {name} must be a sequence of numbers, got {v!r}") from None
            if arr.ndim != 1:
                raise ValueError(f"Travel {name} must be a 1-D sequence of numbers, got shape {arr.shape}")
            coords.append(arr)
        if len({len(v) for v in coords}) != 1 or len(coords[0]) == 0:
            raise ValueError("Travel x, y and z must have the same length (at least 1 point), got "
                             + ", ".join(str(len(v)) for v in coords))
        for name, v in zip(_COORDS, coords):
            object.__setattr__(self, name, v)

    @property
    def coords(self):
        """(n, 3) array of the points."""
        return np.column_stack([self.x, self.y, self.z])

    def __iter__(self):                  # x, y, z = travel
        return iter((self.x, self.y, self.z))

    def __getitem__(self, i):            # travel[0] is x
        return (self.x, self.y, self.z)[i]

    def __len__(self):
        return 3

    def __repr__(self):
        return f"Travel({len(self.x)} points)"

    def __getstate__(self):
        return (self.x, self.y, self.z)

    def __setstate__(self, state):
        for name, v in zip(_COORDS, state):
            object.__setattr__(self, name, v)


def _check_setting(name, value, n_points):
    if name == "travel_path":
        if isinstance(value, Travel):
            return value
        if isinstance(value, Path):
            raise SettingsError("travel_path takes a gc.Travel (a Path is printed): "
                                "gc.Travel(x, y, z) with the same coordinates")
        try:
            if len(value) != 3:
                raise ValueError
            return Travel(*value)
        except (TypeError, ValueError):
            raise SettingsError("travel_path must be a gc.Travel(x, y, z), or (x, y, z): three "
                                f"sequences of the same length, got {value!r}") from None
    if name in PER_POINT_SETTINGS and np.ndim(value) > 0:
        arr = np.array(value, dtype=float)
        if arr.ndim != 1 or len(arr) != n_points:
            raise SettingsError(
                f"{name} must be a number or one value per point ({n_points} values, like x), "
                f"got {arr.size} values")
        for v in arr:
            check_value(name, float(v), stacklevel=6)
        return arr
    return check_value(name, value, stacklevel=6)


def flatten(paths):
    """The Paths of paths (a Path or nested lists/tuples of Paths), in order."""
    if isinstance(paths, Path):
        return [paths]
    if isinstance(paths, Travel):
        raise TypeError("a gc.Travel is not printed and does not go in the list of Paths: "
                        "set it as the travel_path of the Path before it (path.travel_path = travel)")
    if not isinstance(paths, (list, tuple)):
        raise TypeError(f"expected a Path or a list of Paths, got {type(paths).__name__}")
    out = []
    for item in paths:
        out.extend(flatten(item))
    return out


def _reversed(path):
    """The path printed from its end to its start, with the same settings."""
    settings = dict(path.settings)
    for key in PER_POINT_SETTINGS:
        value = settings.get(key)
        if value is not None and np.ndim(value) > 0:
            # value i is for the segment from point i to i + 1; the last one is unused
            value = np.asarray(value)
            settings[key] = np.concatenate([value[:-1][::-1], value[-1:]])
    return Path(path.x[::-1], path.y[::-1], path.z[::-1], **settings)


def sort_paths(paths, allow_reverse=False):
    """
    The paths in nearest neighbor order: starting with the first, each next path
    is the one whose start is closest to the end of the previous one.

    Args:
        paths: a Path or (nested) list of Paths.
        allow_reverse (bool): also print a path backwards (end first) when its
            end is closer, as for infill lines; such a path is a new, reversed Path.

    Returns:
        list of Path (the same Path objects, reordered).
    """
    remaining = flatten(paths)
    if not remaining:
        return []
    starts = np.array([p.start for p in remaining])
    ends = np.array([p.end for p in remaining])
    left = np.ones(len(remaining), dtype=bool)
    order, flipped = [0], [False]
    left[0] = False
    for _ in range(len(remaining) - 1):
        here = starts[order[-1]] if flipped[-1] else ends[order[-1]]
        d = np.linalg.norm(starts - here, axis=1)
        d[~left] = np.inf
        i, flip = int(np.argmin(d)), False
        if allow_reverse:
            d_end = np.linalg.norm(ends - here, axis=1)
            d_end[~left] = np.inf
            j = int(np.argmin(d_end))
            if d_end[j] < d[i]:
                i, flip = j, True
        order.append(i)
        flipped.append(flip)
        left[i] = False
    return [_reversed(remaining[i]) if f else remaining[i] for i, f in zip(order, flipped)]
