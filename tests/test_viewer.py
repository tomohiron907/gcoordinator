"""The browser viewer: gc.preview() without VS Code (gcoordinator/_viewer.py)."""

import base64
import http.client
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

    def test_other_sites_are_refused(self):
        self.assertEqual(self.request("GET", "/data", headers={"Host": "evil.example:80"})[0], 403)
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
            with self.assertRaisesRegex(ValueError, "'browser', 'vscode' or 'none'"):
                gc.preview([square()])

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


def urlopen(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


if __name__ == "__main__":
    unittest.main()
