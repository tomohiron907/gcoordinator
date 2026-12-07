"""
Compare gcoordinator's start/end G-code with what the OrcaSlicer CLI produces.

For each printer, a 20 mm (r = 10 mm) cylinder is sliced by OrcaSlicer with the
printer's default filament and process (no brim/skirt; bed type = the one
gcoordinator uses), then the same cylinder is written by gcoordinator at the
same position with the same temperatures, and the start/end G-code of both are
diffed line by line (numbers equal within 0.001).

    python tools/compare_with_orca.py --profiles /path/to/OrcaSlicer/resources/profiles
    python tools/compare_with_orca.py --profiles DIR --machine "Bambu Lab A1 mini 0.4 nozzle"

--profiles must be OrcaSlicer's resources/profiles of the indexed release (the
one in the source tree; the macOS app packs some vendors into .opc files).
The OrcaSlicer executable must be the same release.
"""

import argparse
import difflib
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

DEFAULT_ORCA = "/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer"
DEFAULT_MACHINES = [
    "Bambu Lab A1 mini 0.4 nozzle",
    "Bambu Lab A1 0.4 nozzle",
    "Bambu Lab P1S 0.4 nozzle",
    "Bambu Lab X1 Carbon 0.4 nozzle",
    "Creality K1C 0.4 nozzle",
    "Creality Ender-3 V3 0.4 nozzle",
    "Prusa MK4S 0.4 nozzle",
    "Voron 2.4 350 0.4 nozzle",
    "Elegoo Neptune 4 Pro 0.4 nozzle",
    "Anycubic Kobra 3 0.4 nozzle",
    "Qidi Q1 Pro 0.4 nozzle",
    "Sovol SV06 0.4 nozzle",
]

RADIUS, HEIGHT, LAYER, SEGMENTS = 10.0, 20.0, 0.2, 128

# curr_bed_type -> filament option holding the first layer bed temperature
BED_TEMP_KEYS = {
    "Cool Plate": "cool_plate_temp_initial_layer",
    "Engineering Plate": "eng_plate_temp_initial_layer",
    "High Temp Plate": "hot_plate_temp_initial_layer",
    "Textured PEI Plate": "textured_plate_temp_initial_layer",
    "Textured Cool Plate": "textured_cool_plate_temp_initial_layer",
    "Supertack Plate": "supertack_plate_temp_initial_layer",
}


# ---------------------------------------------------------------------------
# model
# ---------------------------------------------------------------------------

def ring(n=SEGMENTS, r=RADIUS):
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def write_cylinder_stl(path, cx=0.0, cy=0.0):
    pts, tris = [(x + cx, y + cy) for x, y in ring()], []
    for i in range(SEGMENTS):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % SEGMENTS]
        a = 2 * math.pi * (i + 0.5) / SEGMENTS
        tris += [((0, 0, -1), (0, 0, 0), (x2, y2, 0), (x1, y1, 0)),
                 ((0, 0, 1), (0, 0, HEIGHT), (x1, y1, HEIGHT), (x2, y2, HEIGHT)),
                 ((math.cos(a), math.sin(a), 0), (x1, y1, 0), (x2, y2, 0), (x2, y2, HEIGHT)),
                 ((math.cos(a), math.sin(a), 0), (x1, y1, 0), (x2, y2, HEIGHT), (x1, y1, HEIGHT))]
    with open(path, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for t in tris:
            f.write(struct.pack("<12fH", *t[0], *t[1], *t[2], *t[3], 0))


def gcoordinator_cylinder(gc, np):
    pts = ring() + [ring()[0]]
    x = np.array([p[0] for p in pts])
    y = np.array([p[1] for p in pts])
    layers = int(round(HEIGHT / LAYER))
    return [gc.Path(x, y, np.full_like(x, (i + 1) * LAYER)) for i in range(layers)]


# ---------------------------------------------------------------------------
# OrcaSlicer
# ---------------------------------------------------------------------------

def flattened_process(tree, paths, overrides):
    data = tree.merged(paths)
    for k in ("inherits", "include", "setting_id", "base_id"):
        data.pop(k, None)
    data.update({"from": "User", "instantiation": "true",
                 "name": "gcoordinator compare " + data.get("name", "")})
    data.update(overrides)
    return data


def run_orca(orca, profiles, entry, tree, bed_type, workdir, stl, clear_exclude_area=False):
    machine_file = os.path.join(profiles, *entry["machine"][-1].split("/"))
    if clear_exclude_area:
        # some profiles describe the bed border as an exclusion polygon that the
        # CLI reads as covering the whole bed; slice without it
        machine = tree.merged(entry["machine"])
        for k in ("inherits", "include", "setting_id", "base_id"):
            machine.pop(k, None)
        machine.update({"from": "User", "bed_exclude_area": []})
        machine_file = os.path.join(workdir, "machine.json")
        with open(machine_file, "w", encoding="utf-8") as f:
            json.dump(machine, f, indent=1)
    filament_file = os.path.join(profiles, *entry["filament"][-1].split("/"))
    process = flattened_process(tree, entry["process"], {
        "brim_type": "no_brim", "skirt_loops": "0", "curr_bed_type": bed_type,
        # same layers as the gcoordinator cylinder
        "layer_height": str(LAYER), "initial_layer_print_height": str(LAYER),
    })
    process_file = os.path.join(workdir, "process.json")
    with open(process_file, "w", encoding="utf-8") as f:
        json.dump(process, f, indent=1)
    out = os.path.join(workdir, "orca")
    os.makedirs(out, exist_ok=True)
    cmd = [orca, "--datadir", os.path.join(workdir, "datadir"), "--arrange", "1", "--orient", "0",
           "--slice", "0", "--load-settings", f"{machine_file};{process_file}",
           "--load-filaments", filament_file, "--outputdir", out, stl]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    gcode = os.path.join(out, "plate_1.gcode")
    if not os.path.exists(gcode):
        tail = (res.stdout + res.stderr).strip().splitlines()[-3:]
        raise RuntimeError(f"OrcaSlicer failed (exit {res.returncode}): {' | '.join(tail)}")
    with open(gcode, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def orca_config(lines):
    cfg, inside = {}, False
    for line in lines:
        if line.startswith("; CONFIG_BLOCK_START"):
            inside = True
        elif line.startswith("; CONFIG_BLOCK_END"):
            break
        elif inside and " = " in line:
            k, v = line[2:].split(" = ", 1)
            cfg[k.strip()] = v
    return cfg


def first_value(cfg, key):
    v = cfg.get(key)
    if v is None:
        return None
    v = v.split(",")[0].strip().strip('"')
    try:
        return float(v)
    except ValueError:
        return v


_AXIS = re.compile(r"\b([XYIJ])(-?\d*\.?\d+)")
_OUTER_WALL = ("; FEATURE: Outer wall", ";TYPE:External perimeter", ";TYPE:Outer wall", ";TYPE:WALL-OUTER")


def first_layer_center(lines):
    """
    Center of the cylinder on the first layer: the median center of the arcs
    (G2/G3 I J) if Orca used arc fitting, otherwise the center of the outer
    wall's extent.
    """
    seen, x, y, feature = 0, None, None, None
    centers, xs, ys = [], [], []
    for line in lines:
        if line.startswith("; CHANGE_LAYER") or line.startswith(";LAYER_CHANGE"):
            seen += 1
            if seen == 2:
                break
            continue
        if line.startswith("; FEATURE:") or line.startswith(";TYPE:"):
            feature = line.strip()
        code = line.split(";")[0]
        m = re.match(r"G([0-3])\b", code)
        if seen != 1 or not m:
            continue
        vals = dict(_AXIS.findall(code))
        px, py = x, y
        x = float(vals.get("X", x)) if vals.get("X") is not None or x is not None else None
        y = float(vals.get("Y", y)) if vals.get("Y") is not None or y is not None else None
        if not re.search(r"\bE\d*\.?\d+", code) or feature not in _OUTER_WALL:
            continue
        if m.group(1) in ("2", "3") and "I" in vals and px is not None:
            centers.append((px + float(vals["I"]), py + float(vals.get("J", 0))))
        xs.append(x)
        ys.append(y)
    if centers:
        cx = sorted(c[0] for c in centers)[len(centers) // 2]
        cy = sorted(c[1] for c in centers)[len(centers) // 2]
        return cx, cy
    if not xs:
        raise RuntimeError("no first layer outer wall found")
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def orca_sections(lines):
    """(start_region, end_region) of the Orca output, generously cut."""
    start_i = next(i for i, l in enumerate(lines) if l.startswith("; EXECUTABLE_BLOCK_START")) + 1
    stop = next(i for i in range(start_i, len(lines))
                if lines[i].startswith("; CHANGE_LAYER") or lines[i].startswith(";LAYER_CHANGE"))
    end_i = next(i for i in range(len(lines) - 1, -1, -1) if lines[i].startswith("; EXECUTABLE_BLOCK_END"))
    last_layer = max(i for i in range(len(lines)) if lines[i].startswith("; CHANGE_LAYER")
                     or lines[i].startswith(";LAYER_CHANGE"))
    return lines[start_i:stop], lines[last_layer:end_i]


# ---------------------------------------------------------------------------
# gcoordinator
# ---------------------------------------------------------------------------

def run_gcoordinator(machine, cfg, center, workdir):
    import numpy as np
    import gcoordinator as gc

    settings = json.loads(json.dumps(gc.settings.template_settings))
    p = settings["Print"]
    p["temperature"]["nozzle_temperature"] = first_value(cfg, "nozzle_temperature_initial_layer")
    bed_key = BED_TEMP_KEYS.get(cfg.get("curr_bed_type", "").strip())
    p["temperature"]["bed_temperature"] = first_value(cfg, bed_key) if bed_key else 60
    p["speed"]["travel_speed"] = first_value(cfg, "travel_speed") * 60
    p["layer"]["layer_height"] = LAYER
    p["nozzle"]["nozzle_diameter"] = first_value(cfg, "nozzle_diameter")
    p["nozzle"]["filament_diameter"] = first_value(cfg, "filament_diameter")
    p["origin"] = {"x": center[0], "y": center[1]}

    cwd = os.getcwd()
    os.chdir(workdir)
    try:
        with open("settings.json", "w") as f:
            json.dump(settings, f)
        gc.load_settings("settings.json")
        g = gc.GCode(gcoordinator_cylinder(gc, np), machine=machine)
        g.save("gcoordinator.gcode")
        with open("gcoordinator.gcode", encoding="utf-8") as f:
            text = f.read()
    finally:
        os.chdir(cwd)
    start = text.split(";===== end of start gcode =====")[0].split("=====\n", 1)[1]
    end = text.split(";===== end gcode:", 1)[1].split("=====\n", 1)[1]
    return start.splitlines(), end.splitlines()


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------

_NUM = re.compile(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?")


def norm(lines, orca_side):
    out = []
    for line in lines:
        s = line.rstrip()
        if not s.strip():
            continue
        if orca_side and (s.startswith("M73 ") or s.startswith("; FEATURE:")):
            continue   # progress / feature markers inserted by Orca's post-processing
        out.append(s)
    return out


class Line:
    """A line that compares equal to another if the text matches and numbers agree within 0.001."""

    def __init__(self, s):
        self.s = s
        self.text = _NUM.sub("#", s)
        self.nums = [float(n) for n in _NUM.findall(s)]

    def __eq__(self, other):
        return (self.text == other.text and len(self.nums) == len(other.nums)
                and all(abs(a - b) <= 1e-3 * max(1.0, abs(a)) for a, b in zip(self.nums, other.nums)))

    def __hash__(self):
        return hash(self.text)


def compare(ours, orca):
    """Align our section inside Orca's region. Returns a report dict."""
    a, b = [Line(s) for s in ours], [Line(s) for s in orca]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    blocks = [m for m in sm.get_matching_blocks() if m.size]
    if not blocks:
        return {"ours": len(a), "equal": 0, "hunks": [("replace", ours[:5], orca[:5])],
                "orca_before": [], "orca_after": []}
    lo, hi = blocks[0].b - blocks[0].a, blocks[-1].b + blocks[-1].size + (len(a) - blocks[-1].a - blocks[-1].size)
    lo, hi = max(0, lo), min(len(b), hi)
    sm = difflib.SequenceMatcher(None, a, b[lo:hi], autojunk=False)
    equal, hunks = 0, []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            equal += i2 - i1
        else:
            hunks.append((tag, ours[i1:i2], orca[lo + j1:lo + j2]))
    return {"ours": len(a), "equal": equal, "hunks": hunks,
            "orca_before": orca[:lo], "orca_after": orca[hi:]}


def print_report(name, part, rep, max_hunks):
    ok = rep["equal"] == rep["ours"] and not rep["hunks"]
    print(f"  {part:5s}: {rep['equal']}/{rep['ours']} lines identical"
          + ("" if ok else f", {len(rep['hunks'])} difference(s)"))
    for tag, ours, orca in rep["hunks"][:max_hunks]:
        for s in ours[:6]:
            print(f"      gcoordinator | {s}")
        if len(ours) > 6:
            print(f"      gcoordinator | ... ({len(ours) - 6} more)")
        for s in orca[:6]:
            print(f"      orca         | {s}")
        if len(orca) > 6:
            print(f"      orca         | ... ({len(orca) - 6} more)")
        print("      --")
    if len(rep["hunks"]) > max_hunks:
        print(f"      ... {len(rep['hunks']) - max_hunks} more difference(s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profiles", required=True, help="OrcaSlicer resources/profiles (same release)")
    ap.add_argument("--orca", default=DEFAULT_ORCA, help="OrcaSlicer executable")
    ap.add_argument("--machine", action="append", help="printer name (repeatable)")
    ap.add_argument("--out", help="keep work files here (default: temporary)")
    ap.add_argument("--max-hunks", type=int, default=8)
    args = ap.parse_args()

    os.environ["GCOORDINATOR_ORCA_PROFILES"] = args.profiles
    from gcoordinator.machines import orca as orca_mod
    from gcoordinator.machines.profile import get_machine

    index = orca_mod.load_index()
    tree = orca_mod.LocalProfileTree(args.profiles)
    machines = args.machine or DEFAULT_MACHINES
    root = args.out or tempfile.mkdtemp(prefix="gc-orca-compare-")
    os.makedirs(root, exist_ok=True)
    print(f"OrcaSlicer {index['tag']} profiles, work dir: {root}\n")

    summary = []
    for name in machines:
        print(f"== {name}")
        entry = index["machines"].get(name)
        if entry is None or not entry.get("process") or not entry.get("filament"):
            print("  skipped: not in the index or no default filament/process\n")
            continue
        workdir = os.path.join(root, re.sub(r"[^A-Za-z0-9.]+", "_", name))
        os.makedirs(workdir, exist_ok=True)
        try:
            bed_type = get_machine(name).machine.get("default_bed_type") or "Cool Plate"
            stl = os.path.join(workdir, "cylinder.stl")
            write_cylinder_stl(stl)
            try:
                lines = run_orca(args.orca, args.profiles, entry, tree, bed_type, workdir, stl)
            except RuntimeError as e:
                if "inside the print volume" not in str(e) and "exclusion area" not in str(e):
                    raise
                print("  (retrying without bed_exclude_area)")
                lines = run_orca(args.orca, args.profiles, entry, tree, bed_type, workdir, stl,
                                 clear_exclude_area=True)
            cfg = orca_config(lines)
            center = first_layer_center(lines)   # where Orca's arrange put the cylinder
            ours_start, ours_end = run_gcoordinator(name, cfg, center, workdir)
        except Exception as e:  # noqa: BLE001
            print(f"  error: {e}\n")
            summary.append((name, None, None))
            continue
        orca_start, orca_end = orca_sections(lines)
        print(f"  bed type {cfg.get('curr_bed_type')}, nozzle {first_value(cfg, 'nozzle_temperature_initial_layer'):g}, "
              f"object center ({center[0]:.3f}, {center[1]:.3f})")
        rs = compare(norm(ours_start, False), norm(orca_start, True))
        re_ = compare(norm(ours_end, False), norm(orca_end, True))
        print_report(name, "start", rs, args.max_hunks)
        print_report(name, "end", re_, args.max_hunks)
        extra_before = [s for s in norm(rs["orca_before"], True)]
        if extra_before:
            print(f"  Orca adds before the start G-code: {' | '.join(extra_before[:6])}")
        print()
        summary.append((name, rs, re_))

    print("Summary (identical lines / gcoordinator lines):")
    for name, rs, re_ in summary:
        if rs is None:
            print(f"  {name:36s} error")
        else:
            print(f"  {name:36s} start {rs['equal']:4d}/{rs['ours']:<4d}  end {re_['equal']:4d}/{re_['ours']:<4d}")


if __name__ == "__main__":
    main()
