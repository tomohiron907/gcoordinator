"""
Errors that explain what changed for code written for gcoordinator 0.x, and
warnings for the 0.x names that still work under their new names.

Nothing here does anything but explain. To drop the help, delete this module
and the few lines that use it (grep for "_v0").
"""

import warnings

_PREFIX = "changed in gcoordinator 1.0: "


def warn_renamed(old, new, where, stacklevel=3):
    """Warn that the 0.x name old (still accepted) is now new."""
    warnings.warn(f"{_PREFIX}{where}: '{old}' is now '{new}'. '{old}' still works for now "
                  f"but will be removed; write '{new}'", FutureWarning, stacklevel=stacklevel)


def renamed_kwarg(kwargs, old, new, current, where):
    """
    The value of keyword argument new: kwargs[old] (removed from kwargs, with a
    warning) when the 0.x name old was used, else current.
    """
    if old not in kwargs:
        return current
    warn_renamed(old, new, where, stacklevel=4)
    return kwargs.pop(old)

_MODULE = {
    "PathList": "PathList is removed; use a plain list of Paths (nested lists are fine). "
                "gc.sort_paths(paths) orders them to shorten travels, and a setting is set on "
                "many Paths with a loop: for p in paths: p.print_speed = 20",
    "gui_export": "gc.gui_export() is removed; use gc.preview(paths)",
    "gyroid_infill": "gc.gyroid_infill() is removed; use gc.Infill.gyroid(boundary, spacing=...)",
    "line_infill": "gc.line_infill() is removed; use gc.Infill.line(boundary, spacing=..., angle=...)",
    "load_settings": "gc.load_settings() is removed; name the printer when making the G-code: "
                     "gc.GCode(paths, machine=\"...\") or gc.GCode(paths, gc.Settings.load(\"settings.json\")). "
                     "Settings files are flat and hold only the values to change; speeds are in mm/s "
                     "and fan_speed in percent",
}

_MULTI_AXIS = "multi-axis printing was removed; a Path has only x, y and z"
_PATH = {
    "segment_print_speed": "segment_print_speed is removed; give print_speed one value per point "
                           "(an array as long as x)",
    "segment_extrusion_multiplier": "segment_extrusion_multiplier is removed; give extrusion_multiplier "
                                    "one value per point (an array as long as x)",
    "rot": _MULTI_AXIS,
    "tilt": _MULTI_AXIS,
    "norms": _MULTI_AXIS,
    "kinematics": _MULTI_AXIS,
    "before_gcode": "before_gcode was removed",
    "after_gcode": "after_gcode was removed",
}

_TRANSFORM = {
    "stretch": "Transform.stretch() is removed; use gc.Transform.scale(paths, sx, sy, sz)",
    "rotate_xy": "Transform.rotate_xy() is removed; use gc.Transform.rotate(paths, angle) "
                 "(counterclockwise; rotate_xy turned clockwise, so negate the angle)",
    "move_path": "Transform.move_path() is removed; use gc.Transform.move(paths, x, y, z)",
    "move_pathlist": "Transform.move_pathlist() is removed; use gc.Transform.move(paths, x, y, z) "
                     "with a list of Paths",
}

MOVE_ROTATION = ("Transform.move() only translates now; turn with "
                 "gc.Transform.rotate(paths, angle, center=(x, y)) (the old yaw, around a point you "
                 "choose). roll and pitch were removed")

_GCODE = {
    "start_gcode": "gcode.start_gcode(file) is removed; pass the G-code text: "
                   "gc.GCode(paths, ..., start_gcode=open(\"start.gcode\").read())",
    "end_gcode": "gcode.end_gcode(file) is removed; pass the G-code text: "
                 "gc.GCode(paths, ..., end_gcode=open(\"end.gcode\").read())",
    "full_object": "gcode.full_object is now gcode.paths (the Paths are not modified; "
                   "gcode.path_settings(path) gives the settings in effect for one)",
    "default_settings": "gcode.default_settings is now gcode.resolved.values",
}

_TABLES = {"module": _MODULE, "Path": _PATH, "Transform": _TRANSFORM, "GCode": _GCODE}


def message(where, name):
    """The explanation for a name removed in 1.0, or None."""
    text = _TABLES[where].get(name)
    return _PREFIX + text if text else None


def message_text(text):
    return _PREFIX + text


def raise_if_removed(where, name):
    text = message(where, name)
    if text:
        raise AttributeError(text)


class RemovedNames(type):
    """Metaclass: class attributes removed in 1.0 raise an AttributeError that explains them."""

    def __getattr__(cls, name):
        raise_if_removed(cls.__name__, name)
        raise AttributeError(f"type object '{cls.__name__}' has no attribute '{name}'")


def old_settings_file(path):
    return (f"{path} is a settings file of gcoordinator 0.x. " + _PREFIX +
            "a settings file is flat, names the printer and holds only the values to change "
            "from its presets, e.g. {\"machine\": \"Bambu Lab A1 mini 0.4 nozzle\", "
            "\"print_speed\": 40}. Speeds are in mm/s (were mm/min) and fan_speed in percent "
            "(was 0-255); the nozzle diameter and bed size come from the printer. "
            "Find the printer name with gc.list_machines(search=\"...\").")
