"""
gc.render() and python -m gcoordinator render. Blender is optional, so most tests use a stand-in
for it; test_blender renders a small picture when bpy is installed (skipped otherwise).
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

import gcoordinator as gc
from gcoordinator import __main__ as cli
from gcoordinator import _render

from test_image import tube
from test_machines import A1_MINI, MachineTestBase

SCRIPT = f'''
import numpy as np
import gcoordinator as gc

t = np.linspace(0, 2 * np.pi, 60)
paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2 * (i + 1))) for i in range(5)]
gcode = gc.GCode(paths, machine="{A1_MINI}")
gc.render(gcode, "from_script.png")
'''


class FakeBlender:
    """Stands in for the process that runs _blender.py: keeps what it is given, writes a file."""

    def __init__(self, status=0):
        self.status = status
        self.calls = []

    def __call__(self, command, **kwargs):
        with open(command[-1], encoding="utf-8") as f:
            job = json.load(f)
        with np.load(command[-2]) as d:
            self.calls.append((command, job, dict(d)))
        if not self.status:
            with open(job["output"], "wb") as f:
                f.write(b"picture")
        return subprocess.CompletedProcess(command, self.status, stdout="first\nno GPU, no luck\n")


class RenderTest(MachineTestBase):
    def setUp(self):
        super().setUp()
        self.blender = FakeBlender()
        for patch in (mock.patch.object(_render, "find_python", lambda: ["python-with-bpy", "-I"]),
                      mock.patch.object(_render.subprocess, "run", self.blender)):
            patch.start()
            self.addCleanup(patch.stop)

    def command(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["render", *args])
        return status, out.getvalue(), err.getvalue()

    def test_gcode_lines(self):
        paths = tube()
        paths[0].extrusion_multiplier = 1.5
        paths[1].layer_height = np.linspace(0.1, 0.3, 80)
        info = gc.render(gc.GCode(paths, machine=A1_MINI), "a.png", size=(300, 200), style="lamp")
        self.assertEqual((info["file"], info["style"]), ("a.png", "lamp"))
        with open("a.png", "rb") as f:
            self.assertEqual(f.read(), b"picture")
        command, job, d = self.blender.calls[0]
        self.assertEqual(command[:2], ["python-with-bpy", "-I"])
        self.assertEqual((job["size"], job["style"], job["flat"]), ([300, 200], "lamp", True))
        self.assertEqual(d["lengths"].tolist(), [80] * 10)
        np.testing.assert_allclose(d["width"][:80], 0.6)
        np.testing.assert_allclose(d["height"][:80], 0.2)
        np.testing.assert_allclose(d["height"][80:84], paths[1].layer_height[:4])

    def test_plain_paths(self):
        paths = tube(layers=60)
        for k, p in enumerate(paths):
            p.z = np.full(80, 0.3 * (k + 1))
        gc.render(paths, "a.png")
        _, job, d = self.blender.calls[0]
        np.testing.assert_allclose(d["height"], 0.3)          # the spacing of the layers
        np.testing.assert_allclose(d["width"], 0.4)
        self.assertEqual((job["flat"], job["elevation"]), (False, 20.0))

    def test_errors(self):
        for message, arguments in (("style must be one of", {"style": "oil"}), ("quality must", {"quality": "best"}),
                                   ("#RRGGBB", {"color": "red"}), ("size is", {"size": 800}),
                                   ("elevation must", {"elevation": 100})):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                gc.render(tube(), "a.png", **arguments)
        with self.assertRaisesRegex(ValueError, "must end in .png"):
            gc.render(tube(), "a.jpg")
        self.assertEqual(self.blender.calls, [])
        self.blender.status = 1
        with self.assertRaisesRegex(gc.RenderError, "no GPU, no luck"):
            gc.render(tube(), "a.png")
        self.assertFalse(os.path.exists("a.png"))

    def test_not_installed(self):
        with mock.patch.object(_render, "find_python", lambda: None):
            with mock.patch.object(_render, "unsupported", lambda: None):
                with self.assertRaisesRegex(gc.RenderError, "render --setup"):
                    gc.render(tube(), "a.png")
                self.assertEqual(self.command("--status")[0], 1)
            with mock.patch.object(_render, "unsupported", lambda: "no version for this computer"):
                with self.assertRaisesRegex(gc.RenderError, "no version for this computer"):
                    gc.render(tube(), "a.png")
                self.assertEqual(self.command("--status")[0], 3)
        self.assertEqual(self.command("--status")[0], 0)

    def test_command(self):
        with open("script.py", "w") as f:
            f.write(SCRIPT)
        status, out, err = self.command("script.py", "-o", "out/p.png", "--size", "640x480", "--color", "#FF0000")
        self.assertEqual(status, 0, err)
        self.assertTrue(out.startswith("out/p.png"))
        self.assertEqual(len(self.blender.calls), 1)          # not the gc.render() in the script
        self.assertFalse(os.path.exists("from_script.png"))
        job = self.blender.calls[0][1]
        self.assertEqual((job["size"], job["color"]), ([640, 480], [1, 0, 0]))
        self.assertEqual(self.command("script.py")[0], 0)
        self.assertTrue(os.path.exists("script.png"))
        self.assertEqual(self.command("script.py", "--size", "big")[0], 1)

    def test_settings_of_plain_paths(self):
        self.write_machine_json("Bambu Lab A1 mini 0.8 nozzle", {"inherits": A1_MINI, "nozzle_diameter": 0.8})
        wide = "Bambu Lab A1 mini 0.8 nozzle"
        gc.render(tube(), "a.png", machine=wide)
        gc.render(tube(), "a.png", settings={"machine": wide, "layer_height": 0.5})
        np.testing.assert_allclose(self.blender.calls[0][2]["width"], 0.8 * gc.resolve_settings(
            {"machine": wide}).values["extrusion_multiplier"])
        np.testing.assert_allclose(self.blender.calls[0][2]["height"], 0.2)      # the spacing of the layers
        np.testing.assert_allclose(self.blender.calls[1][2]["height"], 0.5)
        with self.assertRaisesRegex(ValueError, "has its settings already"):
            gc.render(gc.GCode(tube(), machine=A1_MINI), "a.png", machine=wide)

        only_preview = SCRIPT[:SCRIPT.index("gcode =")] + "gc.preview(paths)\n"
        for name, text, arguments, width, note in (
                ("plain.py", only_preview, [], 0.4, True),
                ("plain.py", only_preview, ["--machine", wide], 0.8, False),
                # shows other paths than the ones of its GCode
                ("other.py", only_preview + f"gc.GCode(paths[:2], machine='{wide}')\n", [], 0.8, False)):
            with self.subTest(name, arguments=arguments):
                with open(name, "w") as f:
                    f.write(text)
                status, _, err = self.command(name, *arguments)
                self.assertEqual(status, 0, err)
                d = self.blender.calls[-1][2]
                self.assertEqual(len(d["lengths"]), 5)
                np.testing.assert_allclose(d["width"], width, rtol=0.05)
                self.assertEqual("0.4 mm nozzle" in err, note)

        status, _, err = self.command("plain.py", "--machine", "No such printer")
        self.assertEqual(status, 1)
        self.assertIn("No such printer", err)

    def test_check_does_not_render(self):
        with open("script.py", "w") as f:
            f.write(SCRIPT)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["check", "script.py"]), 0)
        self.assertEqual(self.blender.calls, [])


class SeparationTest(unittest.TestCase):
    def test_gcoordinator_does_not_load_blender(self):
        code = ("import sys, gcoordinator, gcoordinator._render; "
                "assert not {'bpy', 'gcoordinator._blender'} & set(sys.modules)")
        subprocess.run([sys.executable, "-c", code], check=True)
        folder = os.path.dirname(gc.__file__)
        for base, _, files in os.walk(folder):
            for name in files:
                if name.endswith(".py") and name != "_blender.py":
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        self.assertNotRegex(f.read(), r"(?m)^\s*(import|from) (bpy|mathutils)", name)

    @unittest.skipUnless(_render.find_python(), "bpy is not installed (python -m gcoordinator render --setup)")
    def test_blender(self):
        paths = tube(layers=30) + [gc.Path([0, 0], [0, 0], [0.2, 6])]      # and a vertical line
        with tempfile.TemporaryDirectory() as tmp:
            file = os.path.join(tmp, "a.png")
            gc.render(paths, file, size=(160, 120), quality="draft")
            with open(file, "rb") as f:
                head = f.read(24)
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual((int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")), (160, 120))


if __name__ == "__main__":
    unittest.main()
