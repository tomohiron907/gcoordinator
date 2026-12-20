"""
Access to OrcaSlicer printer profiles.

gcoordinator ships a small index (data/orca_index.json.gz) built from one pinned
OrcaSlicer release: for each printer it records the profile files needed to
resolve the printer, its default filament and its default process, and for each
filament preset its files and the printers it is made for. Files are listed in
merge order (root ancestor first, "include"d template files before the profile
that includes them, the profile itself last). At run time only those few JSON files are
downloaded from raw.githubusercontent.com and cached. The profiles themselves
are not bundled with gcoordinator.

Environment variables:
    GCOORDINATOR_ORCA_PROFILES  read profiles from a local OrcaSlicer
                                resources/profiles directory (no download)
    GCOORDINATOR_CACHE_DIR      cache directory (default: platform cache dir)
"""

import collections
import datetime
import glob
import gzip
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request

ORCA_REPO_RAW = "https://raw.githubusercontent.com/SoftFever/OrcaSlicer"
INDEX_PATH = os.path.join(os.path.dirname(__file__), "data", "orca_index.json.gz")


class MachineProfileError(Exception):
    """Raised when a machine profile cannot be found, fetched or rendered."""


# Bed (plate) types, as OrcaSlicer names them (PrintConfig.cpp s_keys_map_BedType),
# with the filament option holding the bed temperature for each (get_bed_temp_key()).
BED_TYPES = {
    "Cool Plate": "cool_plate_temp",
    "Engineering Plate": "eng_plate_temp",
    "High Temp Plate": "hot_plate_temp",
    "Textured PEI Plate": "textured_plate_temp",
    "Textured Cool Plate": "textured_cool_plate_temp",
    "Supertack Plate": "supertack_plate_temp",
}
# enum BedType order (PrintConfig.hpp); some profiles store the number
_BED_TYPE_BY_NUMBER = {"1": "Cool Plate", "2": "Engineering Plate", "3": "High Temp Plate",
                       "4": "Textured PEI Plate", "5": "Textured Cool Plate", "6": "Supertack Plate"}


def normalize_bed_type(value):
    """An OrcaSlicer bed type name, or None for an unknown / default value."""
    if value is None:
        return None
    value = _BED_TYPE_BY_NUMBER.get(str(value), str(value))
    return value if value in BED_TYPES else None


# Bambu Lab's X1, X1 Carbon and X1E: the printers OrcaSlicer gives a Cool Plate when
# their profile names no bed type (Preset::get_default_bed_type); the others get a High Temp Plate
_COOL_PLATE_MODELS = {"BL-P001", "BL-P002", "C13"}


def default_bed_type(machine):
    """The bed type OrcaSlicer chooses for a machine profile (dict) when none is chosen."""
    return (normalize_bed_type(machine.get("default_bed_type"))
            or ("Cool Plate" if machine.get("model_id") in _COOL_PLATE_MODELS else "High Temp Plate"))


def short_filament_name(name):
    """'Bambu PETG Basic @BBL A1M 0.4 nozzle' -> 'Bambu PETG Basic'."""
    return name.split(" @")[0]


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

_index_cache = None


def load_index():
    """Return the bundled index: {"tag": str, "machines": {name: entry}}."""
    global _index_cache
    if _index_cache is None:
        with gzip.open(INDEX_PATH, "rt", encoding="utf-8") as f:
            _index_cache = json.load(f)
    return _index_cache


def orca_tag():
    return load_index()["tag"]


# ---------------------------------------------------------------------------
# File access: local directory, cache, or download
# ---------------------------------------------------------------------------

def cache_dir():
    env = os.environ.get("GCOORDINATOR_CACHE_DIR")
    if env:
        return env
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "gcoordinator", "cache")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "gcoordinator")


def _read_json_file(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_profile_file(relpath, tag):
    """Load one profile JSON (path relative to resources/profiles)."""
    local_root = os.environ.get("GCOORDINATOR_ORCA_PROFILES")
    if local_root:
        return _read_json_file(os.path.join(local_root, *relpath.split("/")))

    cached = os.path.join(cache_dir(), "orca", tag, *relpath.split("/"))
    if os.path.exists(cached):
        return _read_json_file(cached)

    url = f"{ORCA_REPO_RAW}/{tag}/resources/profiles/{urllib.parse.quote(relpath)}"
    req = urllib.request.Request(url, headers={"User-Agent": "gcoordinator"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
    except (urllib.error.URLError, OSError) as e:
        raise MachineProfileError(
            f"could not download OrcaSlicer profile '{relpath}' ({e}). "
            "Check your internet connection, or set GCOORDINATOR_ORCA_PROFILES to a local "
            "OrcaSlicer resources/profiles directory, or give the G-code text with "
            "gc.GCode(..., start_gcode=..., end_gcode=...)."
        ) from e

    os.makedirs(os.path.dirname(cached), exist_ok=True)
    tmp = cached + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, cached)
    return json.loads(data.decode("utf-8-sig"))


def load_chain(paths, tag):
    """Merge profile files given in merge order (later files win)."""
    merged = {}
    for relpath in paths:
        merged.update(load_profile_file(relpath, tag))
    return merged


def load_machine_presets(name):
    """Return (machine, filament, process) dicts, fully inherited, for a printer."""
    index = load_index()
    entry = index["machines"][name]
    tag = index["tag"]
    machine = load_chain(entry["machine"], tag)
    if entry.get("default_bed_type"):
        machine.setdefault("default_bed_type", entry["default_bed_type"])
    if entry.get("model_id"):
        # Bambu Lab's printer model id (e.g. "N1" for the A1 mini), needed for .gcode.3mf
        machine.setdefault("model_id", entry["model_id"])
    bed_type = normalize_bed_type(machine.get("default_bed_type"))
    if bed_type:
        machine["default_bed_type"] = bed_type
    else:
        machine.pop("default_bed_type", None)
    filament = load_chain(entry["filament"], tag) if entry.get("filament") else {}
    process = load_chain(entry["process"], tag) if entry.get("process") else {}
    return machine, filament, process


_compat_cache = {}


def compatible_filaments(machine_name):
    """
    Filament presets usable on an OrcaSlicer printer, as {short name: preset name}.
    Presets made for the printer (listing it in compatible_printers) win over
    the printer-independent ones of OrcaFilamentLibrary (empty compatible_printers).
    """
    index = load_index()
    key = (id(index), machine_name)
    if key not in _compat_cache:
        explicit, universal = {}, {}
        for name, entry in index.get("filaments", {}).items():
            printers = entry.get("printers")
            if not printers:
                universal[short_filament_name(name)] = name
            elif machine_name is not None and machine_name in printers:
                explicit[short_filament_name(name)] = name
        _compat_cache[key] = {**universal, **explicit}
    return dict(_compat_cache[key])


def load_filament_preset(name):
    """The fully inherited filament preset of the given (full) preset name."""
    index = load_index()
    entry = index.get("filaments", {}).get(name)
    if entry is None:
        raise MachineProfileError(f"unknown filament preset: '{name}'")
    return load_chain(entry["files"], index["tag"])


# ---------------------------------------------------------------------------
# Building the index from a local OrcaSlicer checkout (used by tools/)
# ---------------------------------------------------------------------------

class LocalProfileTree:
    """All profiles of a local resources/profiles directory."""

    def __init__(self, root):
        self.root = root
        self.by_key = collections.defaultdict(list)   # (kind, name) -> [(vendor, relpath, data)]
        self.by_rel = {}                              # relpath -> data
        self.load_errors = []
        pattern = os.path.join(root, "*", "*", "**", "*.json")
        for path in sorted(glob.glob(pattern, recursive=True)):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            vendor, kind = rel.split("/")[:2]
            if kind not in ("machine", "filament", "process"):
                continue
            try:
                data = _read_json_file(path)
            except (ValueError, OSError) as e:
                self.load_errors.append((rel, str(e)))
                continue
            if data.get("name"):
                self.by_key[(kind, data["name"])].append((vendor, rel, data))
                self.by_rel[rel] = data

    def find(self, kind, name, vendor):
        cands = self.by_key.get((kind, name), [])
        for cand in cands:
            if cand[0] == vendor:
                return cand
        return cands[0] if cands else None

    def chain(self, kind, name, vendor):
        """Relative paths of the inheritance chain, child first."""
        paths = []
        while name:
            found = self.find(kind, name, vendor)
            if found is None:
                raise KeyError(f"{kind} profile not found: {name}")
            vendor, rel, data = found
            if rel in paths:
                raise KeyError(f"inheritance loop at {name}")
            paths.append(rel)
            name = data.get("inherits")
        return paths

    def merge_order(self, kind, name, vendor, _seen=None):
        """
        Files to merge for a profile, in order (later files win): the root
        ancestor first; before each profile, the profiles it "include"s
        (OrcaSlicer keeps e.g. Bambu Lab start/end G-code in such template files).
        """
        seen = set() if _seen is None else _seen
        order = []
        for rel in reversed(self.chain(kind, name, vendor)):
            if rel in seen:
                raise KeyError(f"include loop at {rel}")
            includes = self.by_rel[rel].get("include") or []
            if isinstance(includes, str):
                includes = [includes]
            for inc in includes:
                order += self.merge_order(kind, inc, rel.split("/")[0], seen | {rel})
            order.append(rel)
        return order

    def compatible_process(self, machine_name, vendor):
        """A process of the vendor listing the machine in compatible_printers
        ("0.20mm Standard" preferred, then any 0.20mm, then the first by name)."""
        names = sorted(
            name for (kind, name), entries in self.by_key.items() if kind == "process"
            for v, _rel, data in entries
            if v == vendor and str(data.get("instantiation", "")).lower() == "true"
            and machine_name in (data.get("compatible_printers") or [])
        )
        for pick in (lambda n: n.startswith("0.20mm Standard"), lambda n: n.startswith("0.20mm"), lambda n: True):
            for n in names:
                if pick(n):
                    return n
        return None

    def merged(self, paths):
        out = {}
        for rel in paths:
            out.update(self.by_rel[rel])
        return out

    def instantiable_machines(self):
        for (kind, name), entries in sorted(self.by_key.items()):
            if kind != "machine":
                continue
            for vendor, _rel, data in entries:
                if str(data.get("instantiation", "")).lower() == "true":
                    yield vendor, name


def first_name(value):
    """default_filament_profile / default_print_profile may be a list or 'a;b'."""
    if not value:
        return None
    if isinstance(value, list):
        value = value[0] if value else ""
    return value.split(";")[0] or None


def build_index(root, tag):
    """Build the bundled index from a local resources/profiles directory."""
    tree = LocalProfileTree(root)
    machines, problems = {}, []
    for vendor, name in tree.instantiable_machines():
        if name in machines:
            problems.append(f"duplicate machine name skipped: {vendor}/{name}")
            continue
        try:
            mchain = tree.merge_order("machine", name, vendor)
        except KeyError as e:
            problems.append(f"{vendor}/{name}: {e}")
            continue
        merged = tree.merged(mchain)
        entry = {"vendor": vendor, "machine": mchain}
        # the printer model (type "machine_model") holds e.g. the default bed type
        model = tree.find("machine", merged.get("printer_model"), vendor) if merged.get("printer_model") else None
        if model and model[2].get("default_bed_type") and not merged.get("default_bed_type"):
            entry["default_bed_type"] = model[2]["default_bed_type"]
        if vendor == "BBL" and model and model[2].get("model_id"):
            # Bambu Lab's printer model id (e.g. "N1"), written into .gcode.3mf files
            entry["model_id"] = model[2]["model_id"]
        for kind, key in (("filament", "default_filament_profile"), ("process", "default_print_profile")):
            pname = first_name(merged.get(key))
            if pname:
                try:
                    entry[kind] = tree.merge_order(kind, pname, vendor)
                    continue
                except KeyError as e:
                    problems.append(f"{vendor}/{name}: {e}")
            if kind == "process":
                # the default is missing (e.g. a typo in the profile): take a compatible process
                fallback = tree.compatible_process(name, vendor)
                if fallback:
                    entry[kind] = tree.merge_order(kind, fallback, vendor)
                    problems.append(f"{vendor}/{name}: using compatible process '{fallback}'")
        default_filament = first_name(merged.get("default_filament_profile"))
        if default_filament and entry.get("filament"):
            entry["default_filament"] = default_filament
        machines[name] = entry

    filaments = {}
    for (kind, fname), entries in sorted(tree.by_key.items()):
        if kind != "filament":
            continue
        for vendor, _rel, data in entries:
            if str(data.get("instantiation", "")).lower() != "true" or fname in filaments:
                continue
            try:
                fentry = {"files": tree.merge_order("filament", fname, vendor)}
            except KeyError as e:
                problems.append(f"{vendor}/{fname}: {e}")
                continue
            printers = [p for p in (data.get("compatible_printers") or []) if p in machines]
            if data.get("compatible_printers") and not printers:
                continue   # made only for printers that are not in the index
            if printers:
                fentry["printers"] = printers
            filaments[fname] = fentry
    return ({"tag": tag, "format": 3, "machines": machines, "filaments": filaments},
            problems + [f"{r}: {e}" for r, e in tree.load_errors])


# ---------------------------------------------------------------------------
# Template context
# ---------------------------------------------------------------------------

# Options OrcaSlicer defines in C++ (PrintConfig.cpp) that the JSON profiles
# therefore often omit. Values approximate Orca's defaults.
ORCA_CODE_DEFAULTS = {
    "chamber_temperature": [0],
    "during_print_exhaust_fan_speed": [60],
    "nozzle_temperature_range_low": [190],
    "nozzle_temperature_range_high": [240],
    "filament_max_volumetric_speed": [12],
    "min_vitrification_temperature": 0,
    "temperature_vitrification": [100],
    "pressure_advance": [0.02],
    "enable_pressure_advance": [0],
    "filament_notes": [""],
    "printer_notes": "",
    "print_settings_id": "",
    "extruded_volume": [0],
    "extruded_weight": [0],
    "extruded_volume_total": 0,
    "extruded_weight_total": 0,
    "position": [0, 0, 0],
    "bed_mesh_algo": "bicubic",
    "bed_mesh_probe_count": [5, 5],
    "required_nozzle_HRC": [0],
    "idle_temperature": [0],
    "zhop": 0,
    "filament_multitool_ramming": [0],
    "z_offset": 0,
    "skirt_distance": 2,
    "belt_printer": 0,
}


def convert_value(v):
    if isinstance(v, list):
        return [convert_value(x) for x in v]
    if not isinstance(v, str):
        return v
    if v == "nil":
        return None
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def extruder_offset(machine):
    """Offset [x, y] of the first extruder. OrcaSlicer writes G-code coordinates
    as print coordinates minus this offset (Bambu Lab P1/X1 series: 0x2)."""
    pts = parse_points(machine.get("extruder_offset") or ["0x0"])
    return list(pts[0]) if pts else [0.0, 0.0]


def parse_points(area):
    """["0x0", "180x0", ...] or "0x0,180x0,..." (some Creality profiles) -> [(x, y), ...]"""
    if isinstance(area, str):
        area = area.split(",")
    pts = []
    for p in area or []:
        try:
            x, y = p.split("x")
            pts.append((float(x), float(y)))
        except (ValueError, AttributeError):
            pass
    return pts


def _first(v, default=0):
    if isinstance(v, list):
        return v[0] if v and v[0] is not None else default
    return default if v is None else v


def _bambu_placeholders(ctx, machine, n_ext, print_info):
    """
    Placeholders OrcaSlicer computes in GCode.cpp and the Bambu Lab profiles use.
    Single filament, loaded in extruder 0, no wipe tower (OrcaSlicer v2.5.3 rules).
    """
    # flush_volumetric_speeds / flush_temperatures, with Orca's fallbacks
    def as_list(v, default):
        if v is None or v == []:
            return [default]
        return [x if isinstance(x, (int, float)) else default for x in (v if isinstance(v, list) else [v])]

    fvs = as_list(ctx.get("filament_flush_volumetric_speed"), 0)
    mvs = as_list(ctx.get("filament_max_volumetric_speed"), 12)
    ftemp = as_list(ctx.get("filament_flush_temp"), 0)
    thigh = as_list(ctx.get("nozzle_temperature_range_high"), 240)
    speeds, temps = [], []
    for i in range(n_ext):
        s = fvs[min(i, len(fvs) - 1)] or mvs[min(i, len(mvs) - 1)]
        t = ftemp[min(i, len(ftemp) - 1)] or thigh[min(i, len(thigh) - 1)]
        speeds.append(s)
        temps.append(t)
    ctx["flush_volumetric_speeds"] = speeds
    ctx["flush_temperatures"] = temps

    ctx["max_print_z"] = int(math.ceil(print_info["max_layer_z"]))
    first_non_support = [0] + [-1] * (n_ext - 1)
    for k in ("first_non_support_filaments", "first_non_support_tools", "first_non_support_hotend"):
        ctx[k] = list(first_non_support)
    for k in ("initial_no_support_tool", "initial_no_support_hotend", "current_hotend",
              "current_filament_id", "current_extruder_id", "current_nozzle_id", "initial_nozzle_id"):
        ctx[k] = 0
    ctx["nozzle_diameter_at_nozzle_id"] = list(ctx.get("nozzle_diameter") or [0.4])
    if "nozzle_volume_type" in ctx and "nozzle_volume_types" not in ctx:
        ctx["nozzle_volume_types"] = ctx["nozzle_volume_type"]
    ctx["filament_map"] = [1]
    ctx["has_tpu_in_first_layer"] = _first(ctx.get("filament_type"), "") == "TPU"
    ctx["hold_chamber_temp_for_flat_print"] = False
    ctx["wipe_tower_center_pos_valid"] = False
    ctx["wipe_tower_center_pos_x"] = ctx["wipe_tower_center_pos_y"] = 0
    ctx["wipe_tower_wait_pos_valid"] = False
    ctx["wipe_tower_wait_pos_x"] = ctx["wipe_tower_wait_pos_y"] = 0
    for scalar, vector in (("retraction_distance_when_cut", "retraction_distances_when_cut"),
                           ("long_retraction_when_cut", "long_retractions_when_cut"),
                           ("retraction_distance_when_ec", "retraction_distances_when_ec"),
                           ("long_retraction_when_ec", "long_retractions_when_ec")):
        ctx.setdefault(vector, [0])
        ctx[scalar] = _first(ctx[vector])


def build_context(machine, filament, process, settings, print_info):
    """
    Build the variables available to start/end G-code templates.

    Args:
        machine, filament, process (dict): Orca presets (may be empty).
        settings (dict): resolved gcoordinator values (mm/s, fan in percent)
            and optionally "bed_type".
        print_info (dict): values computed from the object being printed:
            first_layer_print_min, first_layer_print_max ([x, y], machine coords),
            max_layer_z, total_layer_count, and optionally
            first_nozzle_temperature / first_bed_temperature (of the first path,
            for the *_initial_layer variables).
    """
    ctx = dict(ORCA_CODE_DEFAULTS)
    for preset in (process, filament, machine):
        for k, v in (preset or {}).items():
            ctx[k] = convert_value(v)

    n_ext = len(machine.get("nozzle_diameter") or [0]) or 1
    # Only one filament is loaded; like Orca, extend 1-element vectors to every extruder.
    for k, v in list(ctx.items()):
        if isinstance(v, list) and len(v) == 1 and n_ext > 1:
            ctx[k] = v * n_ext

    def vec(x):
        return [x] * n_ext

    # --- gcoordinator settings under Orca / PrusaSlicer names ---------------
    T, B = settings["nozzle_temperature"], settings["bed_temperature"]
    # the first layer is printed at the first path's temperatures
    T1 = print_info.get("first_nozzle_temperature", T)
    B1 = print_info.get("first_bed_temperature", B)
    for k in ("nozzle_temperature", "temperature"):
        ctx[k] = vec(T)
    for k in ("nozzle_temperature_initial_layer", "first_layer_temperature"):
        ctx[k] = vec(T1)
    ctx["bed_temperature"] = vec(B)
    for k in ("bed_temperature_initial_layer", "first_layer_bed_temperature"):
        ctx[k] = vec(B1)
    ctx["bed_temperature_initial_layer_single"] = B1
    bed_type = normalize_bed_type(settings.get("bed_type")) or default_bed_type(machine)
    ctx["curr_bed_type"] = bed_type
    # the plate specific variables of the current bed hold the bed temperature too
    ctx[BED_TYPES[bed_type]] = vec(B)
    ctx[BED_TYPES[bed_type] + "_initial_layer"] = vec(B1)
    ctx["filament_diameter"] = vec(settings["filament_diameter"])
    ctx["layer_height"] = settings["layer_height"]
    ctx["initial_layer_print_height"] = settings["layer_height"]
    ctx["first_layer_height"] = settings["layer_height"]
    ctx["travel_speed"] = settings["travel_speed"]   # mm/s, like Orca
    fan = settings.get("fan_speed")
    if fan is not None:
        ctx["fan_speed"] = fan

    # gcoordinator-native names (handy in local override templates)
    for k, v in settings.items():
        ctx.setdefault("gc_" + k, v)

    # --- per print values a slicer computes ---------------------------------
    bed = parse_points(machine.get("printable_area"))
    if bed:
        xs, ys = [p[0] for p in bed], [p[1] for p in bed]
        bmin, bmax = [min(xs), min(ys)], [max(xs), max(ys)]
    else:
        bmin, bmax = [0.0, 0.0], [200.0, 200.0]
    ctx["print_bed_min"] = bmin
    ctx["print_bed_max"] = bmax
    ctx["print_bed_size"] = [bmax[0] - bmin[0], bmax[1] - bmin[1]]
    if "printable_height" not in ctx:
        ctx["printable_height"] = 250
    ctx["max_print_height"] = ctx["printable_height"]

    # print_info is in G-code (nozzle) coordinates; Orca's placeholders are in
    # print coordinates = G-code coordinates + extruder offset
    off = extruder_offset(machine)
    pmin = [print_info["first_layer_print_min"][0] + off[0], print_info["first_layer_print_min"][1] + off[1]]
    pmax = [print_info["first_layer_print_max"][0] + off[0], print_info["first_layer_print_max"][1] + off[1]]
    # OrcaSlicer's first layer convex hull always includes the skirt hull: the
    # first layer outline offset by skirt_distance, even with skirt_loops = 0
    # (Print::_make_skirt, except on belt printers).
    margin = ctx.get("skirt_distance", 2)
    margin = margin[0] if isinstance(margin, list) and margin else margin
    if isinstance(margin, (int, float)) and not _first(ctx.get("belt_printer"), 0):
        pmin = [pmin[0] - margin, pmin[1] - margin]
        pmax = [pmax[0] + margin, pmax[1] + margin]
    ctx["first_layer_print_min"] = pmin
    ctx["first_layer_print_max"] = pmax
    ctx["first_layer_print_size"] = [pmax[0] - pmin[0], pmax[1] - pmin[1]]
    ctx["first_layer_center_no_wipe_tower"] = [(pmin[0] + pmax[0]) / 2, (pmin[1] + pmax[1]) / 2]
    ctx["adaptive_bed_mesh_min"] = pmin
    ctx["adaptive_bed_mesh_max"] = pmax
    ctx["max_layer_z"] = print_info["max_layer_z"]
    ctx["total_layer_count"] = print_info["total_layer_count"]
    ctx["layer_num"] = 0
    ctx["layer_z"] = settings["layer_height"]

    for k in ("initial_extruder", "initial_tool", "current_extruder",
              "initial_no_support_extruder", "initial_no_support_filament_id",
              "initial_filament_id"):
        ctx[k] = 0
    ctx["num_extruders"] = n_ext
    ctx["is_extruder_used"] = vec(True)
    ctx["total_toolchanges"] = 0
    ctx["has_wipe_tower"] = False
    ctx["printer_preset"] = machine.get("name", "")
    ctx["print_preset"] = (process or {}).get("name", "")
    ctx["filament_preset"] = vec((filament or {}).get("name", ""))
    ctx["filament_settings_id"] = ctx["filament_preset"]
    ctx["plate_name"] = "gcoordinator"
    ctx["input_filename_base"] = "gcoordinator"

    now = datetime.datetime.now()
    for k in ("year", "month", "day", "hour", "minute", "second"):
        ctx[k] = getattr(now, k)
    ctx["timestamp"] = now.strftime("%Y%m%d-%H%M%S")

    _bambu_placeholders(ctx, machine, n_ext, print_info)

    chamber = ctx.get("chamber_temperature", 0)
    if isinstance(chamber, list):
        chamber = max((c for c in chamber if isinstance(c, (int, float))), default=0)
    ctx["overall_chamber_temperature"] = chamber or 0
    ctx["outer_wall_volumetric_speed"] = _outer_wall_volumetric_speed(ctx, settings)
    return ctx


def _outer_wall_volumetric_speed(ctx, settings):
    """OrcaSlicer's get_outer_wall_volumetric_speed() (GCode.cpp) for extruder 0."""
    def num(v, default):
        v = _first(v, default) if isinstance(v, list) else v
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else default

    filament_d = settings["filament_diameter"]

    def abs_width(v):
        if isinstance(v, list):
            v = _first(v, 0)
        if isinstance(v, str) and v.endswith("%"):
            try:
                return float(v[:-1]) / 100 * filament_d   # as Orca: get_abs_value(.., filament_diameter)
            except ValueError:
                return 0.0
        return float(v) if isinstance(v, (int, float)) else 0.0

    width = abs_width(ctx.get("outer_wall_line_width", 0))
    if width == 0:
        width = abs_width(ctx.get("line_width", 0)) or filament_d
    height = settings["layer_height"]
    mm3_per_mm = height * (width - height * (1 - 0.25 * math.pi))   # Flow::mm3_per_mm()
    speed = num(ctx.get("outer_wall_speed"), 0) * mm3_per_mm
    max_vs = num(ctx.get("filament_max_volumetric_speed"), 12)
    return min(speed, max_vs) if speed > 0 else max_vs
