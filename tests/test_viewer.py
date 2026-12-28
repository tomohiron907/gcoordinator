"""The browser viewer: gc.preview()'s default (gcoordinator/_viewer.py)."""

import base64
import http.client
import importlib
import io
import json
import os
import socket
import sys
import threading
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gcoordinator as gc
from gcoordinator import _viewer
from test_machines import MachineTestBase


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def square(z=0.2, travel=None):
    x = np.array([0, 10, 10, 0, 0], dtype=float)
    y = np.array([0, 0, 10, 10, 0], dtype=float)
    return gc.Path(x, y, np.full(5, z), travel_path=travel)


class PayloadTest(unittest.TestCase):
    def test_coordinates_and_travels(self):
        paths = [square(0.2, gc.Travel([5, 5], [5, 5], [3, 3])), square(0.4)]
        data = _viewer.payload(paths, nozzle=0.6, title="t.py")
        self.assertEqual(data["path_lengths"], [5, 5])
        coords = np.frombuffer(base64.b64decode(data["coords_b64"]), dtype="<f4").reshape(-1, 3)
        np.testing.assert_allclose(coords[5], [0, 0, 0.4], atol=1e-6)
        self.assertEqual(data["travel_path_lengths"], [2, 0])
        travel = np.frombuffer(base64.b64decode(data["travel_coords_b64"]), dtype="<f4").reshape(-1, 3)
        np.testing.assert_allclose(travel, [[5, 5, 3], [5, 5, 3]])
        self.assertEqual((data["nozzleSize"], data["title"]), (0.6, "t.py"))
        json.dumps(data)

    def test_speed_and_extrusion_from_a_gcode(self):
        fast = square(0.2)
        fast.print_speed = [10, 20, 30, 40, 50]
        fast.extrusion_multiplier = 2.0
        gcode = gc.GCode([square(0.2), fast], machine="Bambu Lab A1 mini 0.4 nozzle")
        data = _viewer.payload(gcode.paths, gcode=gcode)
        speed = np.frombuffer(base64.b64decode(data["speed_b64"]), dtype="<f4")
        extrusion = np.frombuffer(base64.b64decode(data["extrusion_b64"]), dtype="<f4")
        self.assertEqual(len(speed), 10)
        default = gcode.resolved.values["print_speed"]
        # the last point repeats the value of the segment before it
        np.testing.assert_allclose(speed, [default] * 5 + [10, 20, 30, 40, 40])
        # E per mm of path, as in the G-code
        e = gcode._extrusion(fast, gcode.path_settings(fast)) / 10
        np.testing.assert_allclose(extrusion[5:9], e, rtol=1e-5)
        self.assertAlmostEqual(extrusion[5] / extrusion[0], 2.0 / gcode.resolved.values["extrusion_multiplier"],
                               places=5)
        self.assertNotIn("speed_b64", _viewer.payload([square()]))       # plain paths: unknown

    def test_selection_without_a_viewer(self):
        with self.assertRaisesRegex(RuntimeError, "gcoordinator view"):
            _viewer.selection(free_port(), vscode_port=0)

    def test_selection_in_the_vs_code_preview(self):
        """The VS Code extension answers GET /selection with its data: the newer one is used."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        data = _viewer.payload([square(), square(0.4)])

        class FakeExtension(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = json.dumps({"app": "gcoordinator-vscode", "version": 3, "time": 2e9,
                                   "paths": [1], "title": "", "path_lengths": data["path_lengths"],
                                   "coords_b64": data["coords_b64"]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeExtension)
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        self.addCleanup(fake.server_close)
        self.addCleanup(fake.shutdown)
        where, title, total, paths = _viewer.selection(free_port(), fake.server_port)
        self.assertEqual((where, total, [p["index"] for p in paths]), ("the VS Code preview", 2, [1]))
        self.assertEqual(paths[0]["min"][2], 0.4)


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.server = _viewer.make_server(0)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body, headers or {})
        resp = conn.getresponse()
        return resp.status, resp.read()

    def test_serves_the_viewer(self):
        status, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"viewer.js", page)
        for name in ("/viewer.js", "/viewer.css"):
            self.assertEqual(self.request("GET", name)[0], 200, name)
        ping = json.loads(self.request("GET", "/ping")[1])
        self.assertEqual(ping["app"], _viewer.APP)

    def test_preview_data_and_tab_opening(self):
        data = json.dumps(_viewer.payload([square()])).encode()
        status, answer = self.request("POST", "/preview", data)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(answer)["open"])          # no tab yet: open one
        self.assertEqual(self.request("GET", "/data")[1], data)
        status, answer = self.request("POST", "/preview", data)
        self.assertFalse(json.loads(answer)["open"])         # just opened: do not open another

    def test_events_tell_an_open_tab(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/events")
        resp = conn.getresponse()
        self.assertEqual(resp.getheader("Content-Type"), "text/event-stream")
        self.assertEqual(resp.fp.readline(), b"data: 0\n")
        state = self.server.RequestHandlerClass.state
        self.assertEqual(state.tabs, 1)
        state.opened_at = -1e9
        answer = json.loads(self.request("POST", "/preview", b"{}")[1])
        self.assertFalse(answer["open"])                     # a tab is open: it updates
        resp.fp.readline()
        self.assertEqual(resp.fp.readline(), b"data: 1\n")
        conn.close()

    def test_selection(self):
        self.assertEqual(self.selection(), {"version": 0, "paths": []})
        self.request("POST", "/preview", json.dumps(_viewer.payload([square(), square(0.4)])).encode())
        status, _ = self.request("POST", "/selection", json.dumps({"version": 1, "paths": [1, 0, 1]}))
        self.assertEqual(status, 200)
        self.assertEqual(self.selection(), {"version": 1, "paths": [0, 1]})
        # selected in the data shown before: refused
        self.assertEqual(self.request("POST", "/selection", json.dumps({"version": 0, "paths": [0]}))[0], 409)
        for bad in (b"[]", b'{"version": 1, "paths": [-1]}', b'{"version": 1, "paths": ["a"]}', b"x"):
            self.assertEqual(self.request("POST", "/selection", bad)[0], 400, bad)
        # new data clears it
        self.request("POST", "/preview", json.dumps(_viewer.payload([square()])).encode())
        self.assertEqual(self.selection(), {"version": 2, "paths": []})
        status, _ = self.request("POST", "/selection", json.dumps({"version": 2, "paths": [0]}),
                                 {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def selection(self):
        answer = json.loads(self.request("GET", "/selection")[1])
        self.assertIsInstance(answer.pop("time"), float)
        return answer

    def test_selection_summary(self):
        tall = gc.Path(np.array([0.0, 5.0]), np.array([0.0, 0.0]), np.array([0.2, 1.0]))
        self.request("POST", "/preview", json.dumps(_viewer.payload([square(), tall], title="t.py")).encode())
        self.request("POST", "/selection", json.dumps({"version": 1, "paths": [0, 1]}))
        where, title, total, paths = _viewer.selection(self.port, vscode_port=0)
        self.assertEqual((where, title, total, [p["index"] for p in paths]),
                         ("the browser viewer", "t.py", 2, [0, 1]))
        self.assertEqual((paths[0]["points"], paths[0]["closed"]), (5, True))
        self.assertAlmostEqual(paths[0]["length"], 40, places=4)
        self.assertEqual((paths[0]["min"], paths[0]["max"]), ([0, 0, 0.2], [10, 10, 0.2]))
        self.assertEqual((paths[1]["start"], paths[1]["end"], paths[1]["closed"]),
                         ([0, 0, 0.2], [5, 0, 1.0], False))
        self.assertNotIn("speed", paths[0])                  # plain paths: unknown
        from gcoordinator.__main__ import main
        with mock.patch.dict(os.environ, {"GCOORDINATOR_VIEWER_PORT": str(self.port)}), \
                mock.patch.object(_viewer, "VSCODE_PORT", 0), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(main(["selection"]), 0)
            self.assertIn("t.py in the browser viewer: 2 of 2 paths selected", out.getvalue())
            self.assertIn("path 0: 5 points, 40.0 mm, z 0.2, from (0, 0, 0.2) to (0, 0, 0.2), closed",
                          out.getvalue())
            self.assertIn("path 1: 2 points", out.getvalue())
            out.truncate(0)
            self.assertEqual(main(["selection", "--json"]), 0)
            self.assertEqual(json.loads(out.getvalue()[out.getvalue().index("{"):])["total"], 2)

    def test_other_sites_are_refused(self):
        self.assertEqual(self.request("GET", "/data", headers={"Host": "evil.example:80"})[0], 403)
        # a host named in GCOORDINATOR_VIEWER_ALLOWED_HOSTS (e.g. Tailscale Serve) is allowed,
        # for the Host and for the Origin; other hosts stay refused
        with mock.patch.dict(os.environ,
                             {"GCOORDINATOR_VIEWER_ALLOWED_HOSTS": "phone.example:8444, other.example:8444"}):
            self.assertEqual(self.request("GET", "/data", headers={"Host": "phone.example:8444"})[0], 200)
            self.assertEqual(self.request("POST", "/preview", b"{}",
                                          {"Host": "phone.example:8444",
                                           "Origin": "https://phone.example:8444"})[0], 200)
            self.assertEqual(self.request("POST", "/preview", b"{}",
                                          {"Host": "phone.example:8444",
                                           "Origin": "https://evil.example"})[0], 403)
            self.assertEqual(self.request("GET", "/data", headers={"Host": "evil.example:8444"})[0], 403)
        status, _ = self.request("POST", "/preview", b"{}", {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertEqual(self.request("POST", "/preview", b"not json")[0], 400)


class PreviewTest(MachineTestBase):
    """gc.preview() to the browser: starts the viewer process, opens a tab once, updates it."""

    def setUp(self):
        super().setUp()
        self.port = free_port()
        env = {"GCOORDINATOR_PREVIEW": "browser", "GCOORDINATOR_VIEWER_PORT": str(self.port)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("GCOORDINATOR_EXPORT_FILE", "GCOORDINATOR_PICKLE_FILE"):
            os.environ.pop(name, None)
        self.addCleanup(self.quit)

    def quit(self):
        try:
            _viewer._request(f"http://127.0.0.1:{self.port}/quit", b"{}")
        except OSError:
            pass

    def test_preview_starts_the_viewer(self):
        with mock.patch("webbrowser.open") as opened, mock.patch("sys.stderr"):
            gc.preview([square()])
            opened.assert_called_once_with(f"http://127.0.0.1:{self.port}/")
            gcode = gc.GCode([square(), square(0.4)], machine="Bambu Lab A1 mini 0.4 nozzle")
            gc.preview(gcode)
            opened.assert_called_once()                      # the same tab
        data = json.loads(urlopen(f"http://127.0.0.1:{self.port}/data"))
        self.assertEqual(data["path_lengths"], [5, 5])
        self.assertEqual(data["nozzleSize"], 0.4)

    def test_another_program_on_the_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", self.port))
            s.listen()
            threading.Thread(target=lambda: s.accept()[0].close(), daemon=True).start()
            with self.assertRaisesRegex(RuntimeError, "GCOORDINATOR_VIEWER_PORT"):
                _viewer.show({"path_lengths": []}, self.port)

    def test_none_and_invalid_modes(self):
        with mock.patch.dict(os.environ, {"GCOORDINATOR_PREVIEW": "none"}), \
                mock.patch.object(_viewer, "show") as show:
            gc.preview([square()])
            show.assert_not_called()
        with mock.patch.dict(os.environ, {"GCOORDINATOR_PREVIEW": "chrome"}):
            with self.assertRaisesRegex(ValueError, "'browser' .*'vscode'.*'auto'.*'none'"):
                gc.preview([square()])

    def test_the_vs_code_extension_only_when_asked(self):
        """Unset: the browser, also when the extension runs. vscode, auto: the extension."""
        preview_module = importlib.import_module("gcoordinator.preview")
        for mode, running, to_vscode, to_browser in ((None, True, False, True),
                                                     ("vscode", True, True, False),
                                                     ("vscode", False, True, False),
                                                     ("auto", True, True, False),
                                                     ("auto", False, True, True)):
            with self.subTest(mode=mode, running=running), mock.patch.dict(os.environ), \
                    mock.patch.object(preview_module, "_send_to_vscode",
                                      return_value=None if running else "refused") as vscode, \
                    mock.patch.object(_viewer, "show", return_value="url") as browser, \
                    mock.patch("sys.stderr"):
                os.environ.pop("GCOORDINATOR_PREVIEW")
                if mode:
                    os.environ["GCOORDINATOR_PREVIEW"] = mode
                gc.preview([square()])
                self.assertEqual((vscode.called, browser.called), (to_vscode, to_browser))

    def test_view_command_shows_the_last_gcode(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "wall.py")
            with open(script, "w") as f:
                f.write("import numpy as np\nimport gcoordinator as gc\n"
                        "t = np.linspace(0, 2 * np.pi, 50)\n"
                        "paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2 * (k + 1)))"
                        " for k in range(3)]\n"
                        "gcode = gc.GCode(paths, machine='Bambu Lab A1 mini 0.4 nozzle')\n")
            with mock.patch("webbrowser.open"), mock.patch("sys.stderr"):
                from gcoordinator.__main__ import main
                self.assertEqual(main(["view", script]), 0)
        data = json.loads(urlopen(f"http://127.0.0.1:{self.port}/data"))
        self.assertEqual((data["path_lengths"], data["title"]), ([50, 50, 50], "wall.py"))
        self.assertIn("speed_b64", data)                     # the GCode's values

    def test_view_command_uses_the_gcode_of_the_previewed_paths(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "wall.py")
            with open(script, "w") as f:
                f.write("import numpy as np\nimport gcoordinator as gc\n"
                        "t = np.linspace(0, 2 * np.pi, 50)\n"
                        "paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2 * (k + 1)),"
                        " print_speed=20 + 10 * k) for k in range(3)]\n"
                        "gc.preview(paths)\n"
                        "gcode = gc.GCode(paths, machine='Bambu Lab A1 mini 0.4 nozzle')\n")
            with mock.patch("webbrowser.open"), mock.patch("sys.stderr"):
                from gcoordinator.__main__ import main
                self.assertEqual(main(["view", script]), 0)
        data = json.loads(urlopen(f"http://127.0.0.1:{self.port}/data"))
        speed = np.frombuffer(base64.b64decode(data["speed_b64"]), dtype="<f4")
        self.assertEqual(sorted(set(speed.tolist())), [20, 30, 40])


def urlopen(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


if __name__ == "__main__":
    unittest.main()
