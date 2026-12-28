import os
import pickle
import sys
import urllib.request
import urllib.error

import numpy as np
import msgpack
from gcoordinator.path import flatten


_calls = 0      # how many times preview() was called (python -m gcoordinator view)
_last = None    # what the last call showed (python -m gcoordinator view)


def preview(paths, port: int = 5163) -> None:
    """
    Show paths in 3D: in the browser, the G-coordinator app, or the gcoordinator
    VS Code extension.

    The destination is chosen automatically:

    * When GCOORDINATOR_EXPORT_FILE / GCOORDINATOR_PICKLE_FILE are set, the
      preview data and a pickle of paths are written to those files. The
      G-coordinator desktop app sets both.
    * Otherwise it is shown in the browser: a local viewer (127.0.0.1) opens a tab,
      and later calls update that tab. The URL is printed to standard error.

    The environment variable GCOORDINATOR_PREVIEW chooses the destination instead of
    the browser: "vscode" (the gcoordinator VS Code extension), "auto" (the extension
    when it runs, else the browser) or "none" (no preview). python -m gcoordinator
    view script.py always shows a script in the browser.

    Args:
        paths: A Path, a (nested) list of Paths, or a GCode (its paths).
        port: The port number the VS Code extension is listening on (default: 5163);
              used when GCOORDINATOR_PREVIEW is "vscode" or "auto".
              The browser viewer uses 5164 (GCOORDINATOR_VIEWER_PORT to change it).

    Returns:
        None
    """
    global _calls, _last
    _calls += 1
    _last = paths
    from gcoordinator.gcode import GCode
    nozzle, gcode = 0.4, None
    if isinstance(paths, GCode):
        gcode = paths
        nozzle = paths.resolved.values["nozzle_diameter"]
        paths = paths.paths

    export_path = os.environ.get('GCOORDINATOR_EXPORT_FILE')
    pickle_path = os.environ.get('GCOORDINATOR_PICKLE_FILE')

    if export_path:
        with open(export_path, 'wb') as f:
            f.write(_pack_paths(paths))
    if pickle_path:
        with open(pickle_path, 'wb') as f:
            pickle.dump(paths, f)
    if export_path or pickle_path:
        return

    mode = os.environ.get('GCOORDINATOR_PREVIEW', 'browser').strip().lower()
    if mode not in ('auto', 'browser', 'vscode', 'none'):
        raise ValueError(f"GCOORDINATOR_PREVIEW is {mode!r}: use 'browser' (the default), 'vscode', "
                         "'auto' (the VS Code extension when it runs, else the browser) or 'none'")
    if mode == 'none':
        return
    if mode in ('auto', 'vscode'):
        error = _send_to_vscode(_pack_paths(paths, gcode), port)
        if error is None:
            return
        if mode == 'vscode':
            print(f"[gcoordinator] preview: Failed to connect to the VSCode extension ({error})", file=sys.stderr)
            print("[gcoordinator] preview: Make sure the gcoordinator extension is installed and VSCode is open.",
                  file=sys.stderr)
            return

    from gcoordinator import _viewer
    title = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    try:
        url = _viewer.show(_viewer.payload(flatten(paths), nozzle, title, gcode))
    except (RuntimeError, OSError) as e:
        print(f"[gcoordinator] preview: the browser viewer failed: {e}", file=sys.stderr)
        return
    print(f"[gcoordinator] preview: {url}", file=sys.stderr)


def _send_to_vscode(data, port):
    """None when the VS Code extension took the data, else why not."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/preview",
        data=data,
        headers={"Content-Type": "application/msgpack"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except urllib.error.URLError as e:
        return e.reason
    except Exception as e:
        return e
    return None


def _pack_paths(paths, gcode=None) -> bytes:
    """
    Encodes the coordinate data as MessagePack
    (flat Float32 binary + path_lengths list).

    Args:
        paths: A Path or a (nested) list of Paths.
        gcode: The GCode of these paths: each point's speed and extrusion are added
            ("speed", "extrusion": Float32 binary like "coords").

    Returns:
        bytes: The MessagePack encoded preview data.
    """
    paths = flatten(paths)
    if not paths:
        print("[gcoordinator] preview: paths is empty.")

    path_lengths = [len(p.coords) for p in paths]
    all_coords = (
        np.concatenate([p.coords.astype(np.float32) for p in paths])
        if paths else np.array([], dtype=np.float32)
    )

    travel_path_lengths = []
    travel_coords_list = []
    for p in paths:
        if p.travel_path is not None:
            tp = p.travel_path
            wps = np.column_stack([
                np.atleast_1d(tp[0]),
                np.atleast_1d(tp[1]),
                np.atleast_1d(tp[2]),
            ]).astype(np.float32)
            travel_path_lengths.append(len(wps))
            travel_coords_list.append(wps.flatten())
        else:
            travel_path_lengths.append(0)

    travel_coords = (
        np.concatenate(travel_coords_list).tobytes()
        if travel_coords_list else b''
    )

    data = {
        "path_lengths": path_lengths,
        "coords": all_coords.tobytes(),
        "travel_path_lengths": travel_path_lengths,
        "travel_coords": travel_coords,
    }
    if gcode is not None:
        from gcoordinator._viewer import point_values
        for key, values in zip(("speed", "extrusion"), point_values(gcode)):
            data[key] = np.concatenate(values).astype(np.float32).tobytes()
    return msgpack.packb(data, use_bin_type=True)
