"""
GCode.report(): what a GCode would print, as a JSON-ready dict, for people
and coding agents to check before printing.
"""

import numpy as np

SCHEMA = 1
BRIDGE_RATIO = 1.8      # thickness / layer_height from which a line may be bridging


def _problem(code, message, count=1, path=None, point=None, **extra):
    out = {"code": code, "message": message, "count": int(count),
           "path": None if path is None else int(path),
           "point": None if point is None else int(point)}
    out.update(extra)
    return out


def measure(gcode, settings):
    from gcoordinator import _thickness
    return _thickness.measure(gcode.paths, [s["layer_height"] for s in settings],
                              gcode.resolved.values["nozzle_diameter"])


_MESSAGES = {
    "unsupported": (
        "{count} part(s) of the print, {length:.0f} mm of line in all, have nothing under them for "
        "more than {max_bridge:g} mm (first: path {path} from point {point}, {thick:.2f} mm above "
        "what is under it): they are printed in the air. Check the z of the first layer and that "
        "each layer stands on the one before it (bridges up to {max_bridge:g} mm are not reported)"),
    "layer_too_thick": (
        "{count} part(s) of the print, {length:.0f} mm of line in all, are about {thick:.2f} mm above "
        "the layer under them, but their layer_height is {lh:g} mm (first: path {path} from point "
        "{point}): they are under-extruded and may not stick. Space the layers by layer_height, or "
        "set layer_height to the real spacing (for non-planar layers one value per point: "
        "gcode.layer_thickness() measures it)"),
    "layer_too_thin": (
        "{count} part(s) of the print, {length:.0f} mm of line in all, are only about {thick:.2f} mm "
        "above the material under them, but their layer_height is {lh:g} mm (first: path {path} from "
        "point {point}): the nozzle presses into the layer under them and over-extrudes. Space the "
        "layers by layer_height, or set layer_height to the real spacing (for non-planar layers one "
        "value per point: gcode.layer_thickness() measures it)"),
    "collision": (
        "{count} part(s) of the print, {length:.0f} mm of line in all, are lower than material printed "
        "before them (first: path {path} from point {point}): the nozzle would run into the print. "
        "Print the lower parts first"),
}


def layer_problems(gcode, measured, thickness_tolerance, max_bridge):
    """Warnings about the thickness of the lines (see _thickness)."""
    from gcoordinator._thickness import runs

    nozzle = gcode.resolved.values["nozzle_diameter"]
    found = {}          # code: [(path, point, length, thickness, layer_height)]
    for i, m in enumerate(measured):
        if len(m.along) == 0:
            continue
        ratio = m.thick / m.layer_height
        step = np.diff(m.along, append=m.along[-1])

        def collect(mask, keep, code_of):
            for a, b in runs(mask):
                length = float(step[a:b].sum())
                if not keep(length):
                    continue
                k = slice(a, b)
                thick = float(np.median(m.thick[k]))
                lh = float(np.median(m.layer_height[k]))
                found.setdefault(code_of(thick / lh), []).append(
                    (i, int(m.segment[a]), length, thick, lh))

        # a bridge (sparse infill, a span between two supports) is at least about two layers
        # above what is under it: thinner is a layer spacing problem whatever its length
        bridging = ratio >= BRIDGE_RATIO
        collect((ratio > 1 + thickness_tolerance) & ~bridging, lambda length: length >= nozzle,
                lambda r: "layer_too_thick")
        collect(bridging & (ratio > 1 + thickness_tolerance), lambda length: length > max_bridge,
                lambda r: "layer_too_thick" if r <= 2.5 else "unsupported")
        collect(ratio < 1 - thickness_tolerance, lambda length: length >= nozzle, lambda r: "layer_too_thin")
        collect(m.hit, lambda length: True, lambda r: "collision")

    out = []
    for code in ("collision", "unsupported", "layer_too_thick", "layer_too_thin"):
        items = found.get(code)
        if not items:
            continue
        path, point, _, thick, lh = items[0]
        length = sum(it[2] for it in items)
        message = _MESSAGES[code].format(count=len(items), length=length, max_bridge=max_bridge,
                                         path=path, point=point, thick=thick, lh=lh)
        out.append(_problem(code, message, len(items), path, point, length_mm=round(length, 1),
                            thickness=round(thick, 3), layer_height=lh,
                            paths=len({it[0] for it in items})))
    return out


def report(gcode, thickness_tolerance=0.5, max_bridge=10.0) -> dict:
    from gcoordinator import _bambu

    settings = [gcode.path_settings(p) for p in gcode.paths]
    stats = gcode._stats(settings)
    info = _bambu.summary(gcode, stats)

    errors = []
    outside = gcode._printable_volume_problem(settings)
    if outside:
        errors.append(_problem("outside_printable_area", outside["message"], outside["count"],
                               outside["path"], outside["point"], position=outside["position"]))

    warnings = []
    flow = gcode._volumetric_speed_problem(settings)
    if flow:
        warnings.append(_problem("volumetric_speed", flow["message"], 1, flow["path"],
                                 value=flow["value"]))

    warnings += layer_problems(gcode, measure(gcode, settings), thickness_tolerance, max_bridge)

    lo = np.array([min(float(p.x.min()) for p in gcode.paths), min(float(p.y.min()) for p in gcode.paths),
                   min(float(p.z.min()) for p in gcode.paths)])
    hi = np.array([max(float(p.x.max()) for p in gcode.paths), max(float(p.y.max()) for p in gcode.paths),
                   max(float(p.z.max()) for p in gcode.paths)])
    return {
        "schema": SCHEMA,
        "gcoordinator": _bambu._version(),
        "machine": gcode.machine.name,
        "filament": gcode.resolved.filament_name,
        "paths": len(gcode.paths),
        "points": int(sum(len(p.x) for p in gcode.paths)),
        "layers": int(stats["layer_count"]),
        "size": [round(float(v), 3) for v in hi - lo],
        "bbox": {"min": [round(float(v), 3) for v in lo], "max": [round(float(v), 3) for v in hi]},
        "time_s": int(round(info["time"])),
        "time": _bambu._duration(info["time"]),
        "filament_mm": round(info["length"], 1),
        "filament_g": round(info["weight"], 2),
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }
