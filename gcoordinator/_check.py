"""
python -m gcoordinator check script.py: run a script and report every
gc.GCode it makes (GCode.report()), optionally with images (gc.save_image()).
"""

import contextlib
import json
import os
import runpy
import sys
import tempfile
import traceback

IMAGE_VIEWS = ("iso", "top", "front")


def run_script(script, preview_to_file=True):
    """([GCode made by the script], error text or None). The script's output goes to stderr.
    gc.preview() writes to a temporary file (no viewer is opened) unless preview_to_file is False."""
    from gcoordinator import _render
    from gcoordinator.gcode import GCode

    made = []
    script = os.path.abspath(script)
    old_argv, old_path, old_recorder = sys.argv, list(sys.path), GCode._recorder
    old_env = os.environ.get("GCOORDINATOR_EXPORT_FILE")
    error = None
    with tempfile.TemporaryDirectory() as tmp:
        # gc.preview() writes its data to a file instead of looking for a viewer
        if preview_to_file:
            os.environ["GCOORDINATOR_EXPORT_FILE"] = os.path.join(tmp, "preview.msgpack")
        GCode._recorder = made
        old_skip, _render._skip = _render._skip, True       # a gc.render() in it would take minutes
        sys.argv = [script]
        sys.path.insert(0, os.path.dirname(script))
        try:
            with contextlib.redirect_stdout(sys.stderr):
                runpy.run_path(script, run_name="__main__")
        except SystemExit as e:
            if e.code not in (None, 0):
                error = f"the script exited with status {e.code}"
        except BaseException as e:
            tb = e.__traceback__
            while tb is not None and tb.tb_frame.f_code.co_filename != script:
                tb = tb.tb_next                     # start at the script, not at runpy
            error = "".join(traceback.format_exception(type(e), e, tb or e.__traceback__))
        finally:
            sys.argv, sys.path[:] = old_argv, old_path
            GCode._recorder = old_recorder
            _render._skip = old_skip
            if old_env is None:
                os.environ.pop("GCOORDINATOR_EXPORT_FILE", None)
            else:
                os.environ["GCOORDINATOR_EXPORT_FILE"] = old_env
    return made, error


def run_and_get_shown(script):
    """
    (what to show of the script, [GCode it made], error text or None): what it passes to gc.preview()
    last, or else its last GCode; None if it made neither. Nothing is shown.
    """
    import importlib
    from gcoordinator.gcode import GCode
    from gcoordinator.path import flatten
    preview_module = importlib.import_module("gcoordinator.preview")   # the module, not gc.preview

    old = os.environ.get("GCOORDINATOR_PREVIEW")
    os.environ["GCOORDINATOR_PREVIEW"] = "none"
    calls, preview_module._last = preview_module._calls, None
    try:
        made, error = run_script(script, preview_to_file=False)
    finally:
        if old is None:
            os.environ.pop("GCOORDINATOR_PREVIEW", None)
        else:
            os.environ["GCOORDINATOR_PREVIEW"] = old
    shown = preview_module._last if preview_module._calls > calls else None
    if shown is None and made:
        shown = made[-1]
    if shown is not None and not isinstance(shown, GCode):
        # the GCode made of the same paths gives their speed and extrusion
        flat = flatten(shown)
        shown = next((g for g in reversed(made) if len(g.paths) == len(flat)
                      and all(a is b for a, b in zip(g.paths, flat))), shown)
    return shown, made, error


def _text(script, results, error):
    lines = [f"{script}: {len(results)} GCode" + ("" if len(results) == 1 else "s")]
    for n, r in enumerate(results, 1):
        (x0, y0, z0), (x1, y1, z1) = r["bbox"]["min"], r["bbox"]["max"]
        sx, sy, sz = r["size"]
        lines += [
            f"GCode {n}: {r['machine']}" + (f", {r['filament']}" if r["filament"] else ""),
            f"  size      {sx:g} x {sy:g} x {sz:g} mm  (x {x0:g}..{x1:g}, y {y0:g}..{y1:g}, z {z0:g}..{z1:g})",
            f"  layers    {r['layers']}   paths {r['paths']}   points {r['points']}",
            f"  time      {r['time']}   filament {r['filament_mm']:g} mm, {r['filament_g']:g} g",
        ]
        for kind in ("errors", "warnings"):
            if not r[kind]:
                lines.append(f"  {kind:9s} none")
            for p in r[kind]:
                lines.append(f"  {kind[:-1].upper()} {p['code']}: {p['message']}")
        for f in r.get("images", []):
            lines.append(f"  image     {f}")
    if error:
        lines += ["SCRIPT ERROR:", error.rstrip()]
    ok = not error and results and all(r["ok"] for r in results)
    if not results and not error:
        lines.append("the script made no gc.GCode: check runs a script that makes one "
                     "(gc.GCode(paths, machine=...)); saving it is not needed")
    lines.append("OK" if ok else "NOT OK")
    return "\n".join(lines)


def main(args) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="python -m gcoordinator check",
        description="Run a script that makes a gc.GCode, and report what each GCode would print: "
                    "size, layers, time, filament, errors and warnings (GCode.report()). "
                    "Exit status: 0 no errors (warnings may be listed), 1 errors or the script failed.")
    parser.add_argument("script", help="the Python script (it is run as python script.py would)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--images", metavar="DIR",
                        help=f"also write PNG images ({', '.join(IMAGE_VIEWS)} views) into DIR")
    parser.add_argument("--thickness-tolerance", type=float, default=0.5,
                        help="how far (0.5 = 50%%) a line's distance to what is under it may be from its "
                             "layer_height, as in GCode.report() (default 0.5)")
    parser.add_argument("--max-bridge", type=float, default=10.0,
                        help="longest unsupported span not reported, mm (default 10)")
    a = parser.parse_args(args)
    if not a.script.endswith(".py"):
        parser.error(f"check runs a Python script (.py), got {a.script!r}")
    if not os.path.isfile(a.script):
        parser.error(f"no such file: {a.script!r}")

    made, error = run_script(a.script)
    results = []
    for n, gcode in enumerate(made, 1):
        r = gcode.report(thickness_tolerance=a.thickness_tolerance, max_bridge=a.max_bridge)
        if a.images:
            from gcoordinator.image import save_image
            os.makedirs(a.images, exist_ok=True)
            stem = os.path.splitext(os.path.basename(a.script))[0]
            suffix = "" if len(made) == 1 else f"_{n}"
            r["images"] = [save_image(gcode, os.path.join(a.images, f"{stem}{suffix}_{v}.png"), view=v)["file"]
                           for v in IMAGE_VIEWS]
        results.append(r)
    ok = not error and bool(results) and all(r["ok"] for r in results)
    if a.json:
        print(json.dumps({"script": a.script, "ok": ok, "script_error": error, "gcodes": results},
                         ensure_ascii=False, indent=1))
    else:
        print(_text(a.script, results, error))
    return 0 if ok else 1
