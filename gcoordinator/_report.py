"""
GCode.report(): what a GCode would print, as a JSON-ready dict, for people
and coding agents to check before printing.
"""

import numpy as np

SCHEMA = 1


def _problem(code, message, count=1, path=None, point=None, **extra):
    out = {"code": code, "message": message, "count": int(count),
           "path": None if path is None else int(path),
           "point": None if point is None else int(point)}
    out.update(extra)
    return out


def report(gcode) -> dict:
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
