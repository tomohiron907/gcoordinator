"""
The preview in the browser: where gc.preview() shows the paths outside the desktop app.

A small HTTP server on 127.0.0.1 (python -m gcoordinator._viewer) serves the
3D viewer (gcoordinator/viewer: the VS Code extension's viewer, with three.js)
and the last data sent by gc.preview(). It runs in its own process, so it
outlives the script: running the script again updates the open tab, and a tab
is opened only when none is. It stops after an hour without use.

    show(paths)                          # from gc.preview()
    python -m gcoordinator view script.py
    python -m gcoordinator selection     # the paths the person clicked in the tab
"""

import base64
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

APP = "gcoordinator-viewer"
DEFAULT_PORT = 5164
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/viewer.js": ("viewer.js", "text/javascript; charset=utf-8"),
    "/viewer.css": ("viewer.css", "text/css; charset=utf-8"),
}
VIEWER_DIR = os.path.join(os.path.dirname(__file__), "viewer")
PING_S = 2              # an open tab gets a ping this often (a closed one is noticed by then)
IDLE_EXIT_S = 3600      # no open tab and no data for this long: the server exits
REOPEN_S = 10           # a tab just opened may not have connected yet


def port():
    return int(os.environ.get("GCOORDINATOR_VIEWER_PORT", DEFAULT_PORT))


def _version():
    from gcoordinator import _bambu
    return _bambu._version()


# ---- the data -------------------------------------------------------------------------

def point_values(gcode):
    """(speed, extrusion) of each point of a GCode's paths, in the order of its paths:
    print_speed (mm/s; the G-code's F is 60 x this) and filament per mm of path (the
    G-code's E over the segment's length). Point i gives the segment from point i to i + 1
    (the last point repeats the value of the segment before it)."""
    speed, extrusion = [], []
    for p in gcode.paths:
        s = gcode.path_settings(p)
        n = len(p.x)
        v = [np.broadcast_to(np.asarray(s[k], dtype=float), n).copy()
             for k in ("print_speed", "layer_height", "extrusion_multiplier")]
        for a in v:
            a[-1] = a[-2]                   # the last point starts no segment
        e = 4 * s["nozzle_diameter"] * v[1] * v[2] / (np.pi * s["filament_diameter"] ** 2)
        speed.append(v[0])
        extrusion.append(e)
    return speed, extrusion


def payload(paths, nozzle=0.4, title="", gcode=None):
    """The viewer's data (the VS Code webview's 'update' message) for a list of Paths.
    With the GCode of these paths, also each point's speed and extrusion (point_values())."""
    def b64(arrays):
        if not arrays:
            return ""
        return base64.b64encode(np.concatenate(arrays).astype("<f4").tobytes()).decode("ascii")

    travel_lengths, travel = [], []
    for p in paths:
        if p.travel_path is None:
            travel_lengths.append(0)
            continue
        tx, ty, tz = (np.atleast_1d(np.asarray(v, dtype=float)) for v in p.travel_path)
        travel_lengths.append(len(tx))
        travel.append(np.column_stack([tx, ty, tz]).ravel())
    data = {
        "title": title,
        "path_lengths": [len(p.coords) for p in paths],
        "coords_b64": b64([p.coords.ravel() for p in paths]),
        "travel_path_lengths": travel_lengths,
        "travel_coords_b64": b64(travel),
        "nozzleSize": float(nozzle),
        "pathColor": "#ffffff",
        "travelColor": "#ffffff",
    }
    if gcode is not None:
        speed, extrusion = point_values(gcode)
        data["speed_b64"], data["extrusion_b64"] = b64(speed), b64(extrusion)
    return data


# ---- the server -----------------------------------------------------------------------

class _State:
    def __init__(self):
        self.data = json.dumps({"title": "", "path_lengths": []}).encode()
        self.version = 0
        self.selection = []     # indices of the paths selected in the tab (in this version)
        self.changed_at = 0.0   # when the data or the selection last changed (time.time())
        self.tabs = 0
        self.opened_at = 0.0
        self.used_at = time.monotonic()
        self.changed = threading.Condition()


class _Handler(BaseHTTPRequestHandler):
    state: _State = None
    server_version = APP

    def log_message(self, *args):
        pass

    def _allowed(self):
        # only pages and scripts of this machine and this server (no DNS rebinding,
        # no posts from other web pages). GCOORDINATOR_VIEWER_ALLOWED_HOSTS adds
        # comma-separated host:port names, e.g. a Tailscale Serve name that
        # proxies to this server, so the viewer can be opened from a phone.
        hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        hosts.update(h.strip() for h in
                     os.environ.get("GCOORDINATOR_VIEWER_ALLOWED_HOSTS", "").split(",") if h.strip())
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in hosts or (origin and origin.split("//")[-1] not in hosts):
            self.send_error(403)
            return False
        return True

    def _send(self, body, content_type="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._allowed():
            return
        state = self.state
        path = self.path.split("?")[0]
        if path in FILES:
            name, content_type = FILES[path]
            with open(os.path.join(VIEWER_DIR, name), "rb") as f:
                self._send(f.read(), content_type)
        elif path == "/data":
            self._send(state.data)
        elif path == "/selection":
            with state.changed:
                body = {"version": state.version, "paths": state.selection, "time": state.changed_at}
            self._send(json.dumps(body).encode())
        elif path == "/ping":
            self._send(json.dumps({"app": APP, "version": _version(), "tabs": state.tabs}).encode())
        elif path == "/events":
            self._events()
        else:
            self.send_error(404)

    def _events(self):
        state = self.state
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with state.changed:
            state.tabs += 1
            seen = -1
        try:
            while True:
                with state.changed:
                    if state.version == seen:
                        state.changed.wait(PING_S)
                    version = state.version
                    state.used_at = time.monotonic()
                if version != seen:
                    self.wfile.write(f"data: {version}\n\n".encode())
                    seen = version
                else:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with state.changed:
                state.tabs -= 1

    def do_POST(self):
        if not self._allowed():
            return
        state = self.state
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/preview":
            try:
                json.loads(body)
            except ValueError:
                self.send_error(400)
                return
            now = time.monotonic()
            with state.changed:
                state.data = body
                state.version += 1
                state.selection = []
                state.changed_at = time.time()
                state.used_at = now
                # open a tab when none is open (and none was opened just now)
                open_tab = state.tabs == 0 and now - state.opened_at > REOPEN_S
                if open_tab:
                    state.opened_at = now
                state.changed.notify_all()
            self._send(json.dumps({"open": open_tab}).encode())
        elif self.path == "/selection":
            try:
                sel = json.loads(body)
                version, paths = sel["version"], sel["paths"]
                if not (isinstance(version, int) and isinstance(paths, list)
                        and all(isinstance(i, int) and i >= 0 for i in paths)):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                self.send_error(400)
                return
            with state.changed:
                if version != state.version:        # selected in data shown before
                    self.send_error(409)
                    return
                state.selection = sorted(set(paths))
                state.used_at = time.monotonic()
                state.changed_at = time.time()
            self._send(b"{}")
        elif self.path == "/quit":
            self._send(b"{}")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self.send_error(404)


def make_server(port_number=0):
    """A server on 127.0.0.1 (port 0: any free port). Run it with serve_forever()."""
    handler = type("Handler", (_Handler,), {"state": _State()})
    server = ThreadingHTTPServer(("127.0.0.1", port_number), handler)
    server.daemon_threads = True
    return server


def serve(port_number):
    server = make_server(port_number)
    state = server.RequestHandlerClass.state

    def exit_when_idle():
        while True:
            time.sleep(60)
            with state.changed:
                idle = state.tabs == 0 and time.monotonic() - state.used_at > IDLE_EXIT_S
            if idle:
                server.shutdown()
                return

    threading.Thread(target=exit_when_idle, daemon=True).start()
    server.serve_forever()


# ---- the client: gc.preview() ---------------------------------------------------------

def _request(url, data=None, timeout=2.0):
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read() or b"{}")


def _ping(base):
    """The running viewer's /ping answer; None when nothing listens; {} for another program."""
    try:
        answer = _request(base + "/ping", timeout=1.0)
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, ConnectionRefusedError) else {}
    except ConnectionRefusedError:
        return None
    except (OSError, ValueError):       # something answered, but not the viewer
        return {}
    return answer if answer.get("app") == APP else {}


def _start_server(port_number):
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([sys.executable, "-m", "gcoordinator._viewer", "--port", str(port_number)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, **kwargs)


def show(data, port_number=None):
    """Send the viewer's data to the browser viewer, starting it and opening a tab if needed.
    Returns the viewer's URL."""
    port_number = port_number or port()
    base = f"http://127.0.0.1:{port_number}"
    running = _ping(base)
    if running and running.get("version") != _version():
        try:                                  # a viewer of another gcoordinator version
            _request(base + "/quit", b"{}")
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.3)
        running = None
    if running == {}:
        raise RuntimeError(f"another program uses port {port_number}; set GCOORDINATOR_VIEWER_PORT "
                           "to a free port for the gcoordinator viewer")
    if running is None:
        _start_server(port_number)
        for _ in range(50):
            time.sleep(0.1)
            if _ping(base):
                break
        else:
            raise RuntimeError(f"the gcoordinator viewer did not start on port {port_number}")
    answer = _request(base + "/preview", json.dumps(data).encode(), timeout=30)
    if answer.get("open"):
        webbrowser.open(base + "/")
    return base + "/"


# ---- python -m gcoordinator selection -------------------------------------------------

VSCODE_PORT = 5163      # the gcoordinator VS Code extension's preview port (gc.preview(port=...))


def _shown(base, vscode):
    """(where, time, title, path_lengths, coords_b64, selected, data) of a viewer, or None."""
    try:
        if vscode:
            sel = _request(base + "/selection", timeout=1.0)
            if sel.get("app") != "gcoordinator-vscode":
                return None
            data = sel
        else:
            if not _ping(base):
                return None
            sel = _request(base + "/selection", timeout=1.0)
            data = _request(base + "/data", timeout=5.0)
    except (OSError, ValueError):      # nothing there, or a viewer without selection
        return None
    if not data.get("path_lengths"):
        return None
    where = "the VS Code preview" if vscode else "the browser viewer"
    return (where, sel.get("time", 0), data.get("title", ""), data["path_lengths"],
            data["coords_b64"], sel.get("paths", []), data)


def selection(port_number=None, vscode_port=None):
    """The paths selected in the viewer the person used last (the browser viewer or the VS Code
    preview): (where, title, number of paths shown,
    [a dict per selected path: index, points, length, start, end, min, max, closed, and when the
    viewer shows a GCode, speed and extrusion: [lowest, highest] (see point_values())]).
    Raises RuntimeError when no viewer shows a print. vscode_port 0: only the browser viewer."""
    vscode_port = VSCODE_PORT if vscode_port is None else vscode_port
    shown = [v for v in (_shown(f"http://127.0.0.1:{port_number or port()}", False),
                         _shown(f"http://127.0.0.1:{vscode_port}", True) if vscode_port else None) if v]
    if not shown:
        raise RuntimeError("no gcoordinator viewer shows a print: show it first "
                           "(python -m gcoordinator view script.py, or gc.preview())")
    where, _, title, lengths, coords_b64, selected, data = max(shown, key=lambda v: v[1])
    coords = np.frombuffer(base64.b64decode(coords_b64), dtype="<f4").reshape(-1, 3)
    values = {k: np.frombuffer(base64.b64decode(data[k + "_b64"]), dtype="<f4")
              for k in ("speed", "extrusion") if data.get(k + "_b64")}
    starts = np.concatenate([[0], np.cumsum(lengths)]).astype(int)
    summaries = []
    for i in selected:
        if i >= len(lengths):
            continue
        c = coords[starts[i]:starts[i + 1]].astype(float)
        summaries.append({
            "index": i,
            "points": len(c),
            "length": float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum()),
            "start": [round(float(v), 3) for v in c[0]],
            "end": [round(float(v), 3) for v in c[-1]],
            "min": [round(float(v), 3) for v in c.min(axis=0)],
            "max": [round(float(v), 3) for v in c.max(axis=0)],
            "closed": bool(np.linalg.norm(c[0] - c[-1]) < 1e-3),
        })
        for k, v in values.items():         # over its segments (the last point starts none)
            seg = v[starts[i]:starts[i + 1] - 1].astype(float)
            summaries[-1][k] = [round(float(seg.min()), 5), round(float(seg.max()), 5)]
    return where, title, len(lengths), summaries


def selection_main(args):
    """python -m gcoordinator selection [--json]: the paths selected in the viewer."""
    if args not in ([], ["--json"]):
        print("usage: python -m gcoordinator selection [--json]\n\n"
              "The paths the person selected in the viewer they used last: the browser viewer or\n"
              "the VS Code preview (click a path; Shift, Ctrl or Cmd + click to add or remove one;\n"
              "Esc to clear). Each is given by its index in the\n"
              "shown list: the paths passed to gc.preview() (flattened), or the GCode's paths.\n"
              "Showing the print again clears the selection.", file=sys.stderr)
        return 2
    try:
        where, title, total, paths = selection()
    except (RuntimeError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    if args == ["--json"]:
        print(json.dumps({"viewer": where, "title": title, "total": total, "selected": paths}, indent=2))
        return 0
    print(f"{title + ' in ' if title else ''}{where}: {len(paths)} of {total} paths selected")
    span = lambda v: f"{v[0]:g}" if v[0] == v[1] else f"{v[0]:g}-{v[1]:g}"
    for p in paths:
        fmt = lambda v: "(" + ", ".join(f"{x:g}" for x in v) + ")"
        z = (f"z {p['min'][2]:g}" if p["min"][2] == p["max"][2]
             else f"z {p['min'][2]:g}-{p['max'][2]:g}")
        print(f"  path {p['index']}: {p['points']} points, {p['length']:.1f} mm, {z}, "
              f"from {fmt(p['start'])} to {fmt(p['end'])}{', closed' if p['closed'] else ''}; "
              f"x {p['min'][0]:g}-{p['max'][0]:g}, y {p['min'][1]:g}-{p['max'][1]:g}"
              + "".join(f"; {k} {span(p[k])} {unit}" for k, unit in
                        (("speed", "mm/s"), ("extrusion", "mm of filament per mm")) if k in p))
    return 0


# ---- python -m gcoordinator view script.py ---------------------------------------------

def main(args):
    """python -m gcoordinator view script.py: run the script and show it in the browser."""
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: python -m gcoordinator view script.py\n\n"
              "Run script.py and show it in the browser: what it passes to gc.preview(), or else\n"
              "the paths of the last gc.GCode it makes. Running it again updates the open tab.",
              file=sys.stderr)
        return 2
    import importlib
    from gcoordinator._check import run_script
    from gcoordinator.gcode import GCode
    from gcoordinator.path import flatten
    preview_module = importlib.import_module("gcoordinator.preview")   # the module, not gc.preview

    # run the script without showing anything, then show its last preview (or its last GCode)
    old = os.environ.get("GCOORDINATOR_PREVIEW")
    os.environ["GCOORDINATOR_PREVIEW"] = "none"
    calls, preview_module._last = preview_module._calls, None
    try:
        made, error = run_script(args[0], preview_to_file=False)
        shown = preview_module._last if preview_module._calls > calls else None
        if shown is None and made:
            shown = made[-1]
        if shown is not None and not isinstance(shown, GCode):
            # the GCode made of the same paths gives their speed and extrusion
            flat = flatten(shown)
            shown = next((g for g in reversed(made) if len(g.paths) == len(flat)
                          and all(a is b for a, b in zip(g.paths, flat))), shown)
        if shown is not None:
            os.environ["GCOORDINATOR_PREVIEW"] = "browser"
            old_argv, sys.argv = sys.argv, [args[0]]       # the tab's title: the script's name
            try:
                preview_module.preview(shown)
            finally:
                sys.argv = old_argv
    finally:
        if old is None:
            os.environ.pop("GCOORDINATOR_PREVIEW", None)
        else:
            os.environ["GCOORDINATOR_PREVIEW"] = old
    if error:
        print(error.rstrip(), file=sys.stderr)
    if shown is None:
        print("the script called no gc.preview() and made no gc.GCode: nothing to show", file=sys.stderr)
        return 1
    return 1 if error else 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="the gcoordinator browser viewer's server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve(parser.parse_args().port)
