"""
gc.render(): a picture of what the print will look like, made with Blender.

Optional. It needs the "bpy" package (Blender as a Python module), which gcoordinator does not
install by itself: it is large, needs Python 3.13, and is licensed under the GPL. Rendering runs
in a separate process (_blender.py), with the Python that has bpy; it may be another one than
the Python that runs the script. Nothing here imports bpy.

    python -m gcoordinator render --setup       # once: makes a Python with bpy in the cache directory
    python -m gcoordinator render vase.py       # writes vase.png
"""

import copy
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

BPY = "bpy>=5.3.1,<6"       # as in pyproject.toml's "render" extra
BPY_PYTHON = "3.13"         # the only Python these versions of bpy run on
STYLES = ("photo", "studio", "lamp")
QUALITY = {"draft": 12, "normal": 48, "high": 160}        # samples per pixel

_skip = False               # python -m gcoordinator check / view: gc.render() in the script does nothing


class RenderError(RuntimeError):
    """The picture could not be rendered, e.g. because Blender (bpy) is not installed."""


# -- the Python that has bpy ---------------------------------------------------

def _env_dir():
    from gcoordinator.machines import orca
    return os.path.join(orca.cache_dir(), "render")


def _env_python():
    return os.path.join(_env_dir(), *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")))


def find_python():
    """
    [python, options...] of a Python that has bpy, or None: GCOORDINATOR_RENDER_PYTHON, this
    Python (the "render" extra), or the one python -m gcoordinator render --setup made.
    """
    given = os.environ.get("GCOORDINATOR_RENDER_PYTHON")
    if given:
        return [given, "-P"]
    # -P: the script's own directory is not searched for modules. (Python 3.11+, as bpy needs)
    if sys.version_info >= (3, 11) and importlib.util.find_spec("bpy") is not None:
        return [sys.executable, "-P"]
    if os.path.exists(os.path.join(_env_dir(), "ready")) and os.path.exists(_env_python()):
        return [_env_python(), "-I"]
    return None


def unsupported():
    """None, or why bpy cannot be installed on this computer."""
    system, machine = platform.system(), platform.machine().lower()
    available = {"Darwin": ("arm64",), "Windows": ("amd64", "arm64"), "Linux": ("x86_64",)}
    if machine in available.get(system, ()):
        return None
    return (f"Blender's Python package has no version for this computer ({system} {machine}); there are ones for "
            "Macs with Apple silicon, Windows, and Linux on x86_64")


def setup():
    """Make a Python environment with bpy in the cache directory (about 400 MB to download, 1 GB on disk)."""
    reason = unsupported()
    if reason:
        raise RenderError(reason)
    env, python = _env_dir(), _env_python()
    ready = os.path.join(env, "ready")
    uv = shutil.which("uv")
    if uv:
        make = [uv, "venv", "--quiet", "--clear", "--no-project", "--python", BPY_PYTHON, env]
        install = [uv, "pip", "install", "--python", python, BPY]
    else:
        base = _python_313()
        if base is None:
            raise RenderError(f"rendering needs Python {BPY_PYTHON}, which was not found. Install uv "
                              "(https://docs.astral.sh/uv/), which gets it by itself, or install Python "
                              f"{BPY_PYTHON}, and run this again")
        make = [*base, "-m", "venv", "--clear", env]
        install = [python, "-m", "pip", "install", BPY]
    if os.path.exists(ready):
        os.remove(ready)
    for command in (make, install, [python, "-I", "-c", "import bpy"]):
        try:
            code = subprocess.run(command, stdout=sys.stderr).returncode
        except OSError as e:
            raise RenderError(f"could not run {command[0]}: {e}") from None
        if code:
            raise RenderError(f"this command failed (its messages are above): {subprocess.list2cmdline(command)}")
    with open(ready, "w", encoding="utf-8") as f:
        f.write(BPY + "\n")
    return python


def _python_313():
    """The command of a Python 3.13, or None."""
    if sys.version_info[:2] == (3, 13) and not getattr(sys, "frozen", False):
        return [sys.executable]
    for command in ([f"python{BPY_PYTHON}"], ["py", f"-{BPY_PYTHON}"]):
        if shutil.which(command[0]):
            try:
                if subprocess.run([*command, "-c", ""], capture_output=True).returncode == 0:
                    return command
            except OSError:
                pass
    return None


# -- the lines -------------------------------------------------------------------

def _layer_height(paths):
    """The spacing of the layers of paths that do not say their layer_height."""
    z = np.unique(np.round([p.z.min() for p in paths], 3))
    z = z[z > 0]
    if len(z) > 1:
        return float(np.median(np.diff(z)))
    return float(z[0]) if len(z) and z[0] <= 1 else 0.2


def lines(paths, settings, nozzle):
    """{"coords", "lengths", "width", "height"} of the printed lines; one width and height per point."""
    width, height = [], []
    for p, s in zip(paths, settings):
        for values, key, factor in ((width, "extrusion_multiplier", nozzle), (height, "layer_height", 1.0)):
            v = np.array(np.broadcast_to(s[key], len(p.x)), dtype=float) * factor
            v[-1] = v[-2]                                 # the last value is not used
            values.append(v)
    return {"coords": np.concatenate([p.coords for p in paths]), "lengths": np.array([len(p.x) for p in paths]),
            "width": np.concatenate(width), "height": np.concatenate(height)}


# -- gc.render --------------------------------------------------------------------

def render(paths, file_path, *, settings=None, machine=None, style="photo", color="#F2EFE9", azimuth=-60, elevation=None,
           size=(1200, 900),
           quality="normal") -> dict:
    """
    Render a picture of what the print will look like, with Blender: every printed line, in
    plastic, under lights. To show a person the result to expect. (To check a shape, use
    gc.save_image(): it takes seconds and needs nothing else.)

    It takes from several seconds to a few minutes. It needs Blender's Python package (bpy), which
    gcoordinator does not install by itself: run python -m gcoordinator render --setup once, or
    install gcoordinator[render] with Python 3.13. The Blender application is not needed.

    Args:
        paths: a GCode (the lines then have the widths and heights it prints: the nozzle and
            layer height come from its printer and settings), a Path, or a (nested) list of Paths.
        file_path (str): the .png file to write.
        settings, machine: for Paths without a GCode, the print settings (a Settings, a dict or a
            settings JSON file) and / or the printer's name, as in gc.GCode(). Without them, the
            lines are drawn for a 0.4 mm nozzle. Unless the settings give layer_height, they are as
            high as the layers are apart.
        style (str): "photo" (on black), "studio" (on a light table) or "lamp" (lit from inside).
        color (str): '#RRGGBB' of the filament.
        azimuth (float): where the camera is, in degrees: 0 on the +x side, -90 in front (-y).
        elevation (float, optional): how far above the bed the camera looks from, in degrees
            (0-90); by default 20, and more for a flat print.
        size (tuple): (width, height) of the picture in pixels.
        quality (str): "draft", "normal" or "high": less grain, but slower.

    Returns:
        dict: {"file", "style", "seconds"}.

    Raises:
        RenderError: bpy is not installed, or Blender failed.
    """
    from gcoordinator.gcode import GCode
    from gcoordinator.image import _hex_color, _to_linear
    from gcoordinator.path import flatten

    if style not in STYLES:
        raise ValueError(f"style must be one of {', '.join(STYLES)}, got {style!r}")
    if quality not in QUALITY:
        raise ValueError(f"quality must be one of {', '.join(QUALITY)}, got {quality!r}")
    if not str(file_path).lower().endswith(".png"):
        raise ValueError(f"render writes a PNG: the file name must end in .png, got {file_path!r}")
    linear = _to_linear(_hex_color(color, default=None))
    try:
        width, height = (int(v) for v in size)
    except (TypeError, ValueError):
        raise ValueError(f"size is (width, height) in pixels, got {size!r}") from None
    if min(width, height) < 16:
        raise ValueError(f"size must be at least 16 x 16 pixels, got {width} x {height}")
    if elevation is not None and not 0 <= elevation <= 90:
        raise ValueError(f"elevation must be 0 to 90 degrees, got {elevation!r}")

    if settings is not None or machine is not None:
        if isinstance(paths, GCode):
            raise ValueError("a GCode has its settings already: give settings / machine only with Paths")
        paths = GCode(paths, settings, machine=machine)
        if paths.resolved.sources["layer_height"] != "settings":       # only the printer's default: the paths know better
            paths.resolved.values["layer_height"] = _layer_height(paths.paths)
    if isinstance(paths, GCode):
        nozzle = paths.resolved.values["nozzle_diameter"]
        values = [paths.path_settings(p) for p in paths.paths]
        paths = paths.paths
    else:
        paths = flatten(paths)
        if not paths:
            raise ValueError("paths contains no Path")
        nozzle = 0.4
        usual = {"extrusion_multiplier": 1.0, "layer_height": _layer_height(paths)}
        values = [{**usual, **p.settings} for p in paths]
    printed = lines(paths, values, nozzle)

    result = {"file": str(file_path), "style": style, "seconds": 0.0}
    if _skip:
        print(f"[gcoordinator] render: {file_path} is not rendered by this command", file=sys.stderr)
        return result
    python = find_python()
    if python is None:
        raise RenderError(unsupported() or
                          "rendering needs Blender's Python package (bpy), which is not installed. Run once: "
                          "python -m gcoordinator render --setup (about 400 MB to download, 1 GB on disk; "
                          "it does not change your project's Python)")

    extent = np.ptp(printed["coords"], axis=0)
    flat = bool(extent[2] < 0.25 * max(extent[:2].max(), 1e-9))
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        data, job, picture = (os.path.join(tmp, name) for name in ("lines.npz", "job.json", "picture.png"))
        np.savez(data, **printed)
        with open(job, "w", encoding="utf-8") as f:
            json.dump({"output": picture, "style": style, "color": [float(v) for v in linear], "flat": flat,
                       "azimuth": float(azimuth), "size": [width, height], "samples": QUALITY[quality],
                       "elevation": float((40 if flat else 20) if elevation is None else elevation)}, f)
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_blender.py")
        try:
            done = subprocess.run([*python, script, data, job], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace")
        except OSError as e:
            raise RenderError(f"could not run {python[0]}: {e}") from None
        if done.returncode or not os.path.exists(picture):
            tail = "\n".join(done.stdout.strip().splitlines()[-15:])
            raise RenderError(f"Blender failed (exit status {done.returncode}):\n{tail}")
        shutil.copyfile(picture, file_path)
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


# -- the command -------------------------------------------------------------------

def main(args) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="python -m gcoordinator render",
        description="Render a picture of what a script prints, with Blender: what it passes to gc.preview(), "
                    "or else its last gc.GCode. It takes from several seconds to a few minutes.")
    parser.add_argument("script", nargs="?", help="the Python script")
    parser.add_argument("-o", "--output", metavar="FILE", help="the .png file to write (default: the script's name)")
    parser.add_argument("--machine", metavar="NAME",
                        help="the printer, for a script that makes no gc.GCode: its nozzle sets the width of the lines")
    parser.add_argument("--settings", metavar="FILE",
                        help="a settings JSON file, for a script that makes no gc.GCode")
    parser.add_argument("--style", choices=STYLES, default="photo",
                        help="photo: on black (default); studio: on a light table; lamp: lit from inside")
    parser.add_argument("--color", default="#F2EFE9", help="'#RRGGBB' of the filament (default: white)")
    parser.add_argument("--azimuth", type=float, default=-60,
                        help="where the camera is, degrees: 0 the +x side, -90 the front (default -60)")
    parser.add_argument("--elevation", type=float,
                        help="how far above the bed it looks from, degrees (default 20; a flat print 40)")
    parser.add_argument("--size", default="1200x900", metavar="WxH", help="pixels (default 1200x900)")
    parser.add_argument("--quality", choices=tuple(QUALITY), default="normal")
    parser.add_argument("--setup", action="store_true",
                        help="install Blender's Python package (bpy) for rendering, once: about 400 MB to "
                             "download, 1 GB on disk, in gcoordinator's cache directory")
    parser.add_argument("--status", action="store_true",
                        help="say whether rendering is set up (exit status 0: yes, 1: not yet, "
                             "3: not possible on this computer)")
    a = parser.parse_args(args)
    from gcoordinator.machines import MachineProfileError
    if a.status:
        python = find_python()
        if python:
            print(f"ready: {python[0]}")
            return 0
        reason = unsupported()
        print(f"not possible: {reason}" if reason else
              "not set up: run python -m gcoordinator render --setup (about 400 MB to download, 1 GB on disk)")
        return 3 if reason else 1
    try:
        if a.setup:
            print(f"ready: {setup()}")
            if not a.script:
                return 0
        if not a.script:
            parser.error("give a script to render, or --setup")
        if not a.script.endswith(".py"):
            parser.error(f"render runs a Python script (.py), got {a.script!r}")
        if not os.path.isfile(a.script):
            parser.error(f"no such file: {a.script!r}")
        from gcoordinator._check import run_and_get_shown
        from gcoordinator.gcode import GCode
        from gcoordinator.path import flatten
        shown, made, error = run_and_get_shown(a.script)
        if error:
            print(error.rstrip(), file=sys.stderr)
            return 1
        if shown is None:
            print("the script called no gc.preview() and made no gc.GCode: nothing to render", file=sys.stderr)
            return 1
        given = {"settings": a.settings, "machine": a.machine}
        if a.settings or a.machine:
            if isinstance(shown, GCode):
                shown = shown.paths
        elif not isinstance(shown, GCode):
            if made:                            # it shows other paths than it prints: with the same settings
                other, shown = flatten(shown), copy.copy(made[-1])
                shown.paths = other
            else:
                print("[gcoordinator] render: the script makes no gc.GCode, so its printer is not known: drawn for "
                      "a 0.4 mm nozzle (--machine or --settings to give it)", file=sys.stderr)
        output = a.output or os.path.splitext(a.script)[0] + ".png"
        os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
        print("[gcoordinator] render: started; it can take a few minutes", file=sys.stderr)
        r = render(shown, output, **given, style=a.style, color=a.color, azimuth=a.azimuth, elevation=a.elevation,
                   size=a.size.lower().split("x"), quality=a.quality)
    except (RenderError, ValueError, MachineProfileError) as e:
        print(f"[gcoordinator] render: {e}", file=sys.stderr)
        return 1
    print(f"{r['file']}  ({r['seconds']:g} s)")
    return 0
