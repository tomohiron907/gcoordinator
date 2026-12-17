"""
The preview in the browser: gc.preview() without VS Code or the desktop app.

A small HTTP server on 127.0.0.1 (python -m gcoordinator._viewer) serves the
3D viewer (gcoordinator/viewer: the VS Code extension's viewer, with three.js)
and the last data sent by gc.preview(). It runs in its own process, so it
outlives the script: running the script again updates the open tab, and a tab
is opened only when none is. It stops after an hour without use.

    show(paths)                          # from gc.preview()
    python -m gcoordinator view script.py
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

def payload(paths, nozzle=0.4, title=""):
    """The viewer's data (the VS Code webview's 'update' message) for a list of Paths."""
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
    return {
        "title": title,
        "path_lengths": [len(p.coords) for p in paths],
        "coords_b64": b64([p.coords.ravel() for p in paths]),
        "travel_path_lengths": travel_lengths,
        "travel_coords_b64": b64(travel),
        "nozzleSize": float(nozzle),
        "pathColor": "#ffffff",
        "travelColor": "#ffffff",
    }


# ---- the server -----------------------------------------------------------------------

class _State:
    def __init__(self):
        self.data = json.dumps({"title": "", "path_lengths": []}).encode()
        self.version = 0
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
        # no posts from other web pages)
        hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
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
                state.used_at = now
                # open a tab when none is open (and none was opened just now)
                open_tab = state.tabs == 0 and now - state.opened_at > REOPEN_S
                if open_tab:
                    state.opened_at = now
                state.changed.notify_all()
            self._send(json.dumps({"open": open_tab}).encode())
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
    preview_module = importlib.import_module("gcoordinator.preview")   # the module, not gc.preview

    old = os.environ.get("GCOORDINATOR_PREVIEW")
    os.environ["GCOORDINATOR_PREVIEW"] = "browser"
    calls = preview_module._calls
    try:
        made, error = run_script(args[0], preview_to_file=False)
        shown = preview_module._calls > calls
        if not shown and made:
            old_argv, sys.argv = sys.argv, [args[0]]       # the tab's title: the script's name
            try:
                preview_module.preview(made[-1])
            finally:
                sys.argv = old_argv
            shown = True
    finally:
        if old is None:
            os.environ.pop("GCOORDINATOR_PREVIEW", None)
        else:
            os.environ["GCOORDINATOR_PREVIEW"] = old
    if error:
        print(error.rstrip(), file=sys.stderr)
    if not shown:
        print("the script called no gc.preview() and made no gc.GCode: nothing to show", file=sys.stderr)
        return 1
    return 1 if error else 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="the gcoordinator browser viewer's server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve(parser.parse_args().port)
