"""
Machine profiles: start/end G-code and machine geometry, looked up by name.

A machine is either an OrcaSlicer printer or a custom machine defined in
<config dir>/machines/<machine name>/:

  * based on another machine (e.g. an A1 mini with a 1.2 mm nozzle):
        machine.json      {"inherits": "Bambu Lab A1 mini 0.8 nozzle",
                           "nozzle_diameter": 1.2}
    Everything not given (bed_size, printable_height, nozzle_diameter, the
    start/end G-code, the filament and process presets) comes from that machine;
    start_gcode.txt / end_gcode.txt next to it replace its G-code.

  * from scratch:
        machine.json      {"bed_size": [220, 220], "printable_height": 250,
                           "nozzle_diameter": 0.4}
        start_gcode.txt
        end_gcode.txt

Resolution order for a machine's start (and, separately, end) G-code:
    1. gcode.start_gcode("file")              (handled by GCode, not here)
    2. a local file:
           <config dir>/machines/<machine name>/start_gcode.txt
           <config dir>/machines/<machine name>/end_gcode.txt
    3. the OrcaSlicer profile of that name

<config dir> is GCOORDINATOR_CONFIG_DIR if set, otherwise
~/.config/gcoordinator (XDG_CONFIG_HOME is honoured) or %APPDATA%\\gcoordinator.
Override files use the same placeholder language as OrcaSlicer, e.g.
M190 S[bed_temperature_initial_layer_single] or {nozzle_temperature[0]}.
"""

import copy
import difflib
import json
import os
import warnings
import re

from gcoordinator.machines import macro, orca
from gcoordinator.machines.orca import MachineProfileError

_HEATING_RE = re.compile(r"^\s*(M104|M109|M140|M190)\b", re.M | re.I)
_START_MACRO_RE = re.compile(r"^\s*(PRINT_START|START_PRINT)\b", re.M | re.I)


def config_dir():
    env = os.environ.get("GCOORDINATOR_CONFIG_DIR")
    if env:
        return env
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "gcoordinator")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "gcoordinator")


def _safe_dirname(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def override_dir(name):
    """Directory holding the local start/end G-code overrides of a machine."""
    return os.path.join(config_dir(), "machines", _safe_dirname(name))


CUSTOM_MACHINE_FILE = "machine.json"
CUSTOM_MACHINE_EXAMPLE = '{"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}'
DERIVED_MACHINE_EXAMPLE = '{"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}'
_CUSTOM_KEYS = ("inherits", "bed_size", "printable_height", "nozzle_diameter")


def _read_custom_machine(name):
    """
    The validated machine.json of a custom machine, or None.

    Keys: inherits (name of the machine it is based on), bed_size [x, y],
    printable_height, nozzle_diameter. Without inherits, the other three are required.
    """
    path = os.path.join(override_dir(name), CUSTOM_MACHINE_FILE)
    if not os.path.isfile(path):
        return None, path
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise TypeError("not a JSON object")
        unknown = sorted(set(data) - set(_CUSTOM_KEYS))
        if unknown:
            raise KeyError(f"unknown keys {unknown}; allowed: {list(_CUSTOM_KEYS)}")
        out = {}
        if data.get("inherits") is not None:
            if not isinstance(data["inherits"], str) or not data["inherits"]:
                raise TypeError("inherits must be a machine name")
            out["inherits"] = data["inherits"]
        else:
            missing = [k for k in _CUSTOM_KEYS[1:] if k not in data]
            if missing:
                raise KeyError(f"missing {missing} (or give 'inherits')")
        if "bed_size" in data:
            bx, by = (float(v) for v in data["bed_size"])
            out["bed_size"] = [bx, by]
        for key in ("printable_height", "nozzle_diameter"):
            if key in data:
                out[key] = float(data[key])
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise MachineProfileError(
            f"invalid {path}: {e}. Expected for example {CUSTOM_MACHINE_EXAMPLE} "
            f"or {DERIVED_MACHINE_EXAMPLE}"
        ) from e
    return out, path


def _custom_machine_dict(name, custom, base=None):
    """An OrcaSlicer-style machine dict: the base machine's with the custom values."""
    machine = copy.deepcopy(base) if base is not None else {"printer_model": name}
    machine["name"] = name
    if "bed_size" in custom:
        bx, by = custom["bed_size"]
        machine["printable_area"] = ["0x0", f"{bx:g}x0", f"{bx:g}x{by:g}", f"0x{by:g}"]
    if "printable_height" in custom:
        machine["printable_height"] = f"{custom['printable_height']:g}"
    if "nozzle_diameter" in custom:
        machine["nozzle_diameter"] = [f"{custom['nozzle_diameter']:g}"]
    return machine


def _read_override(name, which):
    path = os.path.join(override_dir(name), f"{which}_gcode.txt")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return f.read(), path
    return None, None


class MachineProfile:
    """
    A printer: its start/end G-code templates and bed geometry.

    Attributes:
        name (str): the machine name (an OrcaSlicer printer name).
        bed_min, bed_max (list | None): printable area corners [x, y] in mm.
        printable_height (float | None): maximum Z in mm.
        nozzle_diameter (float | None): nozzle diameter of the first extruder.
        start_source, end_source (str): where each template came from.
    """

    def __init__(self, name, machine, filament, process, start_template, end_template,
                 start_source, end_source):
        self.name = name
        self.machine = machine
        self.filament = filament
        self.process = process
        self.start_template = start_template
        self.end_template = end_template
        self.start_source = start_source
        self.end_source = end_source

        pts = orca.parse_points(machine.get("printable_area"))
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.bed_min, self.bed_max = [min(xs), min(ys)], [max(xs), max(ys)]
        else:
            self.bed_min = self.bed_max = None
        height = orca.convert_value(machine.get("printable_height"))
        self.printable_height = height if isinstance(height, (int, float)) else None
        nd = orca.convert_value(machine.get("nozzle_diameter"))
        nd = nd[0] if isinstance(nd, list) and nd else nd
        self.nozzle_diameter = nd if isinstance(nd, (int, float)) else None

    def __repr__(self):
        return f"MachineProfile({self.name!r})"

    @property
    def bed_center(self):
        if self.bed_min is None:
            return None
        return [(self.bed_min[0] + self.bed_max[0]) / 2, (self.bed_min[1] + self.bed_max[1]) / 2]

    def apply_to(self, settings):
        """
        Fill gcoordinator default settings (get_default_settings()) with what
        comes from the machine: the nozzle diameter, and the origin when the
        settings have none (the bed center, like OrcaSlicer places an object).
        Modifies and returns `settings`.
        """
        if self.nozzle_diameter is None:
            raise MachineProfileError(f"the profile of '{self.name}' has no nozzle_diameter")
        settings["nozzle_diameter"] = self.nozzle_diameter
        if settings.get("x_origin") is None or settings.get("y_origin") is None:
            if self.bed_center is None:
                raise MachineProfileError(
                    f"the profile of '{self.name}' has no printable_area; set Print.origin in the settings")
            # the nozzle (G-code) position is the print position minus the extruder offset
            off = orca.extruder_offset(self.machine)
            settings["x_origin"] = self.bed_center[0] - off[0]
            settings["y_origin"] = self.bed_center[1] - off[1]
        return settings

    def dummy_print_info(self):
        """Print-dependent values for previewing the G-code without an object."""
        cx, cy = self.bed_center or [100.0, 100.0]
        off = orca.extruder_offset(self.machine)
        cx, cy = cx - off[0], cy - off[1]   # G-code coordinates of the bed center
        return {
            "first_layer_print_min": [cx - 25, cy - 25],
            "first_layer_print_max": [cx + 25, cy + 25],
            "max_layer_z": 50.0,
            "total_layer_count": 250,
        }

    def render(self, settings, print_info):
        """
        Render the start and end G-code.

        Args:
            settings (dict): gcoordinator default settings (temperatures etc.).
            print_info (dict): see orca.build_context().

        Returns:
            tuple[str, str]: (start_gcode, end_gcode)
        """
        start_ctx = orca.build_context(self.machine, self.filament, self.process, settings, print_info)
        # OrcaSlicer renders the end G-code with the state at the end of the print
        end_ctx = dict(start_ctx,
                       layer_num=max(0, print_info["total_layer_count"] - 1),
                       layer_z=print_info["max_layer_z"])
        out = []
        for which, template, source, ctx in (("start", self.start_template, self.start_source, start_ctx),
                                             ("end", self.end_template, self.end_source, end_ctx)):
            try:
                out.append(macro.render(template, ctx))
            except macro.MacroError as e:
                raise MachineProfileError(
                    f"cannot render the {which} G-code of '{self.name}' ({source}): {e}. "
                    f"Put a replacement in {os.path.join(override_dir(self.name), which + '_gcode.txt')} "
                    f"or use gcode.{which}_gcode('path/to/file')."
                ) from e
        return out[0], out[1]

    @staticmethod
    def start_heats(start_gcode):
        """True if the start G-code heats the bed/nozzle itself (or calls a PRINT_START macro)."""
        return bool(_HEATING_RE.search(start_gcode) or _START_MACRO_RE.search(start_gcode))


def _gcode_text(v):
    if isinstance(v, list):
        return "\n".join(v)
    return v or ""


_machine_cache = {}
_resolving = []   # names being resolved, to detect inherits loops


def _get_base_machine(name, base_name, custom_path):
    if base_name == name or base_name in _resolving:
        chain = " -> ".join(_resolving + [name, base_name])
        raise MachineProfileError(f"inherits loop in {custom_path}: {chain}")
    _resolving.append(name)
    try:
        return get_machine(base_name)
    except MachineProfileError as e:
        raise MachineProfileError(f"{custom_path}: cannot use inherits '{base_name}': {e}") from e
    finally:
        _resolving.pop()



def get_machine(name):
    """
    Look up a machine by name (an OrcaSlicer printer name, or a machine that
    only exists as local override files).

    Raises:
        MachineProfileError: unknown machine, or the profile cannot be downloaded.
    """
    if name in _machine_cache:
        return _machine_cache[name]

    start_override, start_path = _read_override(name, "start")
    end_override, end_path = _read_override(name, "end")
    custom, custom_path = _read_custom_machine(name)
    index = orca.load_index()

    if name in index["machines"]:
        if custom is not None:
            warnings.warn(f"{custom_path} is ignored: '{name}' is an OrcaSlicer printer", stacklevel=2)
        machine, filament, process = orca.load_machine_presets(name)
        orca_source = f"OrcaSlicer {index['tag']}"
    elif custom is not None and "inherits" in custom:
        base = _get_base_machine(name, custom["inherits"], custom_path)
        machine = _custom_machine_dict(name, custom, base.machine)
        filament, process = base.filament, base.process
        if start_override is None:
            start_override, start_path = base.start_template, None
            start_inherited = f"inherited from '{base.name}': {base.start_source}"
        if end_override is None:
            end_override, end_path = base.end_template, None
            end_inherited = f"inherited from '{base.name}': {base.end_source}"
        orca_source = None
    elif custom is not None:
        if start_override is None or end_override is None:
            raise MachineProfileError(
                f"the custom machine '{name}' needs start_gcode.txt and end_gcode.txt "
                f"next to {custom_path} (or \"inherits\" in it to use another machine's)")
        machine, filament, process = _custom_machine_dict(name, custom), {}, {}
        orca_source = None
    else:
        hint = difflib.get_close_matches(name, list_machines(), n=5, cutoff=0.5)
        msg = f"unknown machine: '{name}'."
        if hint:
            msg += " Did you mean: " + ", ".join(repr(h) for h in hint) + "?"
        msg += " Use gcoordinator.list_machines(search='...') to find the exact name."
        if start_override is not None or end_override is not None:
            msg += (f" To define it as a custom machine, add {custom_path}, "
                    f"e.g. {CUSTOM_MACHINE_EXAMPLE}.")
        raise MachineProfileError(msg)

    if start_override is not None:
        start = start_override
        start_source = f"local file {start_path}" if start_path else start_inherited
    else:
        start, start_source = _gcode_text(machine.get("machine_start_gcode")), orca_source
    if end_override is not None:
        end = end_override
        end_source = f"local file {end_path}" if end_path else end_inherited
    else:
        end, end_source = _gcode_text(machine.get("machine_end_gcode")), orca_source

    profile = MachineProfile(name, machine, filament, process, start, end, start_source, end_source)
    _machine_cache[name] = profile
    return profile


def list_machines(vendor=None, search=None):
    """
    List machine names usable with GCode(..., machine=...).

    Args:
        vendor (str, optional): only machines of this OrcaSlicer vendor
            (e.g. "BBL" for Bambu Lab, "Creality", "Prusa"; case-insensitive).
        search (str, optional): only names containing every word of this
            string (case-insensitive), e.g. "a1 mini".

    Returns:
        list[str]: sorted machine names, including custom machines
        (directories with a machine.json in the config directory).
    """
    machines = orca.load_index()["machines"]
    names = set()
    for name, entry in machines.items():
        if vendor is None or entry["vendor"].lower() == vendor.lower():
            names.add(name)
    local_root = os.path.join(config_dir(), "machines")
    if vendor is None and os.path.isdir(local_root):
        for d in os.listdir(local_root):
            if os.path.isfile(os.path.join(local_root, d, CUSTOM_MACHINE_FILE)):
                names.add(d)
    if search:
        words = search.lower().split()
        names = {n for n in names if all(w in n.lower() for w in words)}
    return sorted(names)


def list_vendors():
    """List OrcaSlicer vendor names (for list_machines(vendor=...))."""
    return sorted({e["vendor"] for e in orca.load_index()["machines"].values()})


def show_machine_gcode(name, settings=None):
    """
    Print the start/end G-code of a machine rendered with the current
    settings (or gcoordinator defaults) and a dummy 50 mm object at the bed center.

    Returns:
        str: the printed text.
    """
    from gcoordinator.settings import get_default_settings, load_current_settings

    profile = get_machine(name)
    if settings is None:
        settings = get_default_settings(load_current_settings()[0])
    settings = profile.apply_to(dict(settings))
    start, end = profile.render(settings, profile.dummy_print_info())
    text = (f";===== start gcode: {name} ({profile.start_source}) =====\n{start}\n"
            f";===== end gcode: {name} ({profile.end_source}) =====\n{end}\n")
    print(text)
    return text
