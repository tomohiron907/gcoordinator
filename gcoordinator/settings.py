"""
Print settings.

A settings file (or a Settings object) names the printer, the filament and the
bed (plate) type, and holds only the values to change from their presets:

    {
        "machine": "Bambu Lab A1 mini 0.4 nozzle",
        "filament": "Bambu PETG Basic",
        "bed_type": "Cool Plate",
        "nozzle_temperature": 245,
        "print_speed": 60
    }

Each value is resolved, later winning:

    gcoordinator default < OrcaSlicer preset (printer, filament, process)
        < settings < Path setting (a number, or one value per point)

Only plain values are taken from the presets, never slicer rules (first layer
speeds, cooling by layer time, ...), so a value given on a Path is always used
as it is. Units: mm, mm/s, degrees Celsius, fan speed in percent.
"""

import difflib
import json
import math
import os
import warnings

import numpy as np

from gcoordinator.machines import orca
from gcoordinator.machines.orca import BED_TYPES, MachineProfileError


class SettingsError(ValueError):
    """Raised for an invalid settings value or settings file."""


# key: (kind, unit, description)
SETTINGS = {
    "machine":               ("name",   "",     "printer (gc.list_machines())"),
    "filament":              ("name",   "",     "filament (gc.list_filaments(machine))"),
    "bed_type":              ("name",   "",     "bed / plate type (gc.list_bed_types())"),
    "origin":                ("point",  "mm",   "G-code position of the object's (0, 0); default: bed center"),
    "layer_height":          ("pos",    "mm",   "layer height used for the extrusion amount"),
    "print_speed":           ("pos",    "mm/s", "printing speed"),
    "travel_speed":          ("pos",    "mm/s", "travel speed"),
    "fan_speed":             ("pct",    "%",    "part cooling fan speed"),
    "nozzle_temperature":    ("nonneg", "°C",   "nozzle temperature"),
    "bed_temperature":       ("nonneg", "°C",   "bed temperature"),
    "filament_diameter":     ("pos",    "mm",   "filament diameter"),
    "extrusion_multiplier":  ("pos",    "",     "extrusion (flow) multiplier"),
    "retraction":            ("bool",   "",     "retract when traveling between paths"),
    "retraction_distance":   ("nonneg", "mm",   "retraction length"),
    "unretraction_distance": ("nonneg", "mm",   "length pushed back after a travel; default: retraction_distance"),
    "z_hop":                 ("bool",   "",     "lift the nozzle when traveling between paths"),
    "z_hop_distance":        ("nonneg", "mm",   "z hop height"),
}

# Defaults when neither the presets nor the settings give a value
BUILTIN_DEFAULTS = {
    "layer_height": 0.2,
    "print_speed": 50,
    "travel_speed": 150,
    "fan_speed": 100,
    "nozzle_temperature": 210,
    "bed_temperature": 60,
    "filament_diameter": 1.75,
    "extrusion_multiplier": 1.0,
    "retraction": False,
    "retraction_distance": 0.8,
    "z_hop": False,
    "z_hop_distance": 0.4,
}

# Settings a Path may override (gc.Path(..., print_speed=30))
PATH_SETTINGS = (
    "layer_height", "print_speed", "travel_speed", "fan_speed", "nozzle_temperature",
    "bed_temperature", "extrusion_multiplier", "retraction", "retraction_distance",
    "unretraction_distance", "z_hop", "z_hop_distance",
)

# Values in effect for the whole object, the same for every Path
OBJECT_VALUES = ("nozzle_diameter", "filament_diameter", "x_origin", "y_origin")

# Speeds above this are probably still in mm/min (gcoordinator < 1.0)
_SUSPICIOUS_SPEED = 1000


def _is_number(v):
    return (isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_))
            and math.isfinite(v))


def _check(key, value):
    if key not in SETTINGS:
        hint = difflib.get_close_matches(key, list(SETTINGS), n=1)
        msg = f"unknown setting '{key}'"
        if hint:
            msg += f" (did you mean '{hint[0]}'?)"
        if key in ("nozzle_diameter", "bed_size"):
            msg = f"'{key}' comes from the printer (machine) and cannot be set"
        raise SettingsError(msg + ". Known settings: " + ", ".join(SETTINGS))
    return check_value(key, value, stacklevel=5)


def check_value(key, value, stacklevel=4):
    """Check the value of a known setting (SETTINGS) and return it."""
    kind, unit, _ = SETTINGS[key]
    if kind == "name":
        if not isinstance(value, str) or not value.strip():
            raise SettingsError(f"{key} must be a non-empty string, got {value!r}")
        return value
    if kind == "bool":
        if not isinstance(value, (bool, np.bool_)):
            raise SettingsError(f"{key} must be True or False, got {value!r}")
        return bool(value)
    if kind == "point":
        if isinstance(value, dict) and set(value) == {"x", "y"}:
            value = [value["x"], value["y"]]
        if not (isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_number(v) for v in value)):
            raise SettingsError(f"{key} must be [x, y] in mm, got {value!r}")
        return [float(value[0]), float(value[1])]
    if not _is_number(value):
        raise SettingsError(f"{key} must be a number ({unit}), got {value!r}")
    if kind == "pos" and value <= 0:
        raise SettingsError(f"{key} must be greater than 0, got {value!r}")
    if kind == "nonneg" and value < 0:
        raise SettingsError(f"{key} must not be negative, got {value!r}")
    if kind == "pct" and not 0 <= value <= 100:
        raise SettingsError(f"{key} is in percent (0-100), got {value!r}")
    if unit == "mm/s" and value > _SUSPICIOUS_SPEED:
        warnings.warn(f"{key} = {value} mm/s is very fast; speeds are in mm/s (not mm/min)",
                      stacklevel=stacklevel)
    return value


class Settings:
    """
    Print settings: the printer, filament and bed type, and values that differ
    from the presets. Settings are immutable; use updated() for a changed copy.

        settings = gc.Settings(machine="Bambu Lab A1 mini 0.4 nozzle",
                               filament="Bambu PETG Basic", nozzle_temperature=245)
        settings = gc.Settings.load("settings.json")
    """

    def __init__(self, **values):
        checked = {}
        for key, value in values.items():
            if value is None:
                continue
            checked[key] = _check(key, value)
        object.__setattr__(self, "_values", checked)

    def __setattr__(self, name, value):
        raise AttributeError("Settings are immutable; use settings.updated(name=value)")

    @classmethod
    def load(cls, path):
        """Read a settings JSON file."""
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise SettingsError(f"{path} is not valid JSON: {e}") from e
        if not isinstance(data, dict):
            raise SettingsError(f"{path} must contain a JSON object")
        if "Print" in data or "Hardware" in data:
            raise SettingsError(
                f"{path} is a settings file of gcoordinator < 1.0. Convert it with "
                f"gc.Settings.from_legacy({str(path)!r}).save('settings.json') "
                "and check the result: speeds are now in mm/s and the fan speed in percent.")
        try:
            return cls(**data)
        except SettingsError as e:
            raise SettingsError(f"{path}: {e}") from e

    @classmethod
    def from_legacy(cls, data):
        """
        Convert the settings of gcoordinator < 1.0 (a dict or a JSON file path):
        speeds mm/min -> mm/s, fan 0-255 -> percent, Hardware.machine -> machine.
        The nozzle diameter, bed size and kinematics are dropped (they come from
        the printer). Every value of the old file is kept, so all of them
        override the presets: remove the ones you want from the presets.
        """
        if not isinstance(data, dict):
            with open(data, encoding="utf-8") as f:
                data = json.load(f)
        p = data.get("Print", {})

        def get(*keys):
            node = p
            for k in keys:
                if not isinstance(node, dict) or k not in node:
                    return None
                node = node[k]
            return node

        speed = lambda v: None if v is None else round(v / 60, 3)   # noqa: E731
        fan = get("fan_speed", "fan_speed")
        origin = get("origin")
        values = {
            "machine": (data.get("Hardware") or {}).get("machine"),
            "origin": [origin["x"], origin["y"]] if isinstance(origin, dict) and "x" in origin else None,
            "layer_height": get("layer", "layer_height"),
            "print_speed": speed(get("speed", "print_speed")),
            "travel_speed": speed(get("speed", "travel_speed")),
            "fan_speed": None if fan is None else round(fan / 255 * 100, 1),
            "nozzle_temperature": get("temperature", "nozzle_temperature"),
            "bed_temperature": get("temperature", "bed_temperature"),
            "filament_diameter": get("nozzle", "filament_diameter"),
            "extrusion_multiplier": get("extrusion_option", "extrusion_multiplier"),
            "retraction": get("travel_option", "retraction"),
            "retraction_distance": get("travel_option", "retraction_distance"),
            "unretraction_distance": get("travel_option", "unretraction_distance"),
            "z_hop": get("travel_option", "z_hop"),
            "z_hop_distance": get("travel_option", "z_hop_distance"),
        }
        return cls(**values)

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._values, f, indent=4, ensure_ascii=False)
            f.write("\n")

    def updated(self, **values):
        """A copy with the given values changed (None removes a value)."""
        merged = dict(self._values)
        merged.update(values)
        return Settings(**merged)

    def to_dict(self):
        return dict(self._values)

    def get(self, key, default=None):
        return self._values.get(key, default)

    def __getitem__(self, key):
        return self._values[key]

    def __contains__(self, key):
        return key in self._values

    def __iter__(self):
        return iter(self._values)

    def __eq__(self, other):
        return isinstance(other, Settings) and self._values == other._values

    def __repr__(self):
        return "Settings(" + ", ".join(f"{k}={v!r}" for k, v in self._values.items()) + ")"


def as_settings(settings):
    """Settings from a Settings object, a dict, a JSON file path or None."""
    if settings is None:
        return Settings()
    if isinstance(settings, Settings):
        return settings
    if isinstance(settings, dict):
        return Settings(**settings)
    if isinstance(settings, (str, os.PathLike)):
        return Settings.load(settings)
    raise TypeError(f"settings must be a Settings, a dict or a file path, not {type(settings).__name__}")


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------

def _preset_number(preset, key):
    v = orca.convert_value((preset or {}).get(key))
    if isinstance(v, list):
        v = v[0] if v else None
    return v if _is_number(v) else None


class ResolvedSettings:
    """
    The values in effect, with where each came from.

    Attributes:
        machine (MachineProfile): the printer.
        filament_name (str | None): the filament preset (full OrcaSlicer name).
        filament (dict): the filament preset values.
        bed_type (str): OrcaSlicer bed type name.
        values (dict): the values in effect: the Path defaults (PATH_SETTINGS) and
            the values of the whole object (OBJECT_VALUES).
        sources (dict): for each key of values: "settings", "machine preset", ...
        preset_values (dict): the preset's value of a key, where there is one.
        max_volumetric_speed (float | None): the filament's limit in mm³/s.
    """

    def __init__(self, machine, filament_name, filament, bed_type, values, sources,
                 preset_values, settings, max_volumetric_speed):
        self.machine = machine
        self.filament_name = filament_name
        self.filament = filament
        self.bed_type = bed_type
        self.values = values
        self.sources = sources
        self.preset_values = preset_values
        self.settings = settings
        self.max_volumetric_speed = max_volumetric_speed

    def rows(self):
        """One dict per setting (for display, e.g. in a GUI):
        key, value, unit, source, preset (the preset's value, if any)."""
        def src(key):
            return "settings" if key in self.settings else None

        filament_label = self.filament_name or "(none)"
        rows = [
            {"key": "machine", "value": self.machine.name, "unit": "",
             "source": src("machine") or "argument", "preset": None},
            {"key": "filament", "value": filament_label, "unit": "",
             "source": src("filament") or "machine default", "preset": None},
            {"key": "bed_type", "value": self.bed_type, "unit": "",
             "source": src("bed_type") or "machine default", "preset": None},
        ]
        units = {k: SETTINGS[k][1] for k in SETTINGS}
        units.update(nozzle_diameter="mm", x_origin="mm", y_origin="mm")
        for key in OBJECT_VALUES + PATH_SETTINGS:
            rows.append({"key": key, "value": self.values[key], "unit": units.get(key, ""),
                         "source": self.sources[key], "preset": self.preset_values.get(key)})
        return rows

    def show(self):
        """Print the settings in effect and where each came from."""
        lines = []
        for r in self.rows():
            value = r["value"]
            if isinstance(value, float):
                value = f"{value:g}"
            text = f"{value} {r['unit']}".strip()
            line = f"{r['key']:<22} {text:<38} {r['source']}"
            preset = r["preset"]
            if r["source"] == "settings" and _is_number(preset) and preset != r["value"]:
                line += f"   (preset {preset:g})"
            lines.append(line)
        text = "\n".join(lines)
        print(text)
        return text


def _preset_defaults(machine, filament, process, bed_type):
    """{key: (value, source)} of the values the presets give."""
    out = {}

    def take(key, preset, preset_key, label, transform=None):
        v = _preset_number(preset, preset_key)
        if v is not None:
            out[key] = (transform(v) if transform else v, f"{label} preset ({preset_key})")

    take("nozzle_temperature", filament, "nozzle_temperature", "filament")
    take("bed_temperature", filament, BED_TYPES[bed_type], "filament")
    take("fan_speed", filament, "fan_max_speed", "filament")
    take("filament_diameter", filament, "filament_diameter", "filament")
    flow = _preset_number(filament, "filament_flow_ratio")
    print_flow = _preset_number(process, "print_flow_ratio")
    if flow is not None or print_flow is not None:
        out["extrusion_multiplier"] = (round((flow or 1.0) * (print_flow or 1.0), 6),
                                       "filament preset (filament_flow_ratio)")
    take("retraction_distance", machine, "retraction_length", "machine")
    take("retraction_distance", filament, "filament_retraction_length", "filament")
    take("z_hop_distance", machine, "z_hop", "machine")
    take("z_hop_distance", filament, "filament_z_hop", "filament")
    take("layer_height", process, "layer_height", "process")
    take("print_speed", process, "outer_wall_speed", "process")
    take("travel_speed", process, "travel_speed", "process")
    return out


def resolve_settings(settings=None, *, machine=None, filament=None, bed_type=None):
    """
    Resolve the settings in effect.

    Args:
        settings: a Settings, a dict, a settings JSON file path, or None.
        machine, filament, bed_type (str, optional): override those of `settings`.

    Returns:
        ResolvedSettings

    Raises:
        SettingsError: invalid settings, or no printer.
        MachineProfileError: unknown printer or filament.
    """
    from gcoordinator.machines.profile import get_machine, override_dir

    settings = as_settings(settings)
    overrides = {k: v for k, v in (("machine", machine), ("filament", filament), ("bed_type", bed_type))
                 if v is not None}
    if overrides:
        settings = settings.updated(**overrides)

    if "machine" not in settings:
        raise SettingsError(
            "no printer specified. Name it, e.g. "
            "gc.GCode(full_object, machine=\"Bambu Lab A1 mini 0.4 nozzle\"), "
            "or set \"machine\" in the settings. Find the name with "
            "gc.list_machines(search=\"...\"). A printer OrcaSlicer does not know can be "
            f"defined with machine.json in {override_dir('<machine name>')}.")
    profile = get_machine(settings["machine"])

    # filament
    if "filament" in settings:
        filament_name = profile.filament_preset_name(settings["filament"])
        filament_preset = orca.load_filament_preset(filament_name)
    else:
        filament_name = profile.default_filament_name
        filament_preset = profile.filament

    # bed type
    if "bed_type" in settings:
        bed = settings["bed_type"]
        if bed not in BED_TYPES:
            raise SettingsError(f"unknown bed_type '{bed}'. Known: " + ", ".join(BED_TYPES))
    else:
        bed = profile.default_bed_type

    values, sources, preset_values = {}, {}, {}
    for key, value in BUILTIN_DEFAULTS.items():
        values[key], sources[key] = value, "gcoordinator default"
    for key, (value, source) in _preset_defaults(profile.machine, filament_preset,
                                                 profile.process, bed).items():
        values[key], sources[key], preset_values[key] = value, source, value
    for key in settings:
        if key in values:
            values[key], sources[key] = settings[key], "settings"

    if (values["bed_temperature"] == 0 and sources["bed_temperature"].startswith("filament preset")
            and values["nozzle_temperature"] > 0):
        warnings.warn(
            f"the filament preset '{filament_name}' gives no bed temperature (0 °C) for the "
            f"{bed}: OrcaSlicer does not recommend this filament on it. Choose another "
            "bed_type or set bed_temperature.",
            stacklevel=2,
        )

    if "unretraction_distance" in settings:
        values["unretraction_distance"], sources["unretraction_distance"] = settings["unretraction_distance"], "settings"
    else:
        values["unretraction_distance"] = values["retraction_distance"]
        sources["unretraction_distance"] = "= retraction_distance"

    values["nozzle_diameter"] = profile.nozzle_diameter
    sources["nozzle_diameter"] = "machine preset (nozzle_diameter)"
    if "origin" in settings:
        values["x_origin"], values["y_origin"] = settings["origin"]
        sources["x_origin"] = sources["y_origin"] = "settings (origin)"
    else:
        values["x_origin"], values["y_origin"] = profile.bed_center_gcode()
        sources["x_origin"] = sources["y_origin"] = "machine (bed center)"

    return ResolvedSettings(
        machine=profile, filament_name=filament_name, filament=filament_preset, bed_type=bed,
        values={k: values[k] for k in OBJECT_VALUES + PATH_SETTINGS}, sources=sources,
        preset_values=preset_values, settings=settings,
        max_volumetric_speed=_preset_number(filament_preset, "filament_max_volumetric_speed"),
    )


def show_settings(settings=None, *, machine=None, filament=None, bed_type=None):
    """Print the settings in effect and where each value came from (see resolve_settings)."""
    return resolve_settings(settings, machine=machine, filament=filament, bed_type=bed_type).show()


def list_bed_types():
    """Bed (plate) type names for the bed_type setting."""
    return list(BED_TYPES)


__all__ = [
    "BUILTIN_DEFAULTS", "MachineProfileError", "OBJECT_VALUES", "PATH_SETTINGS", "ResolvedSettings",
    "SETTINGS", "Settings", "SettingsError", "as_settings", "check_value", "list_bed_types", "resolve_settings", "show_settings",
]
