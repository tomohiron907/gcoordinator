"""python -m gcoordinator check script.py"""

import contextlib
import io
import json
import os

from gcoordinator import __main__ as cli

from test_machines import A1_MINI, MachineTestBase

SCRIPT = f'''
import numpy as np
import gcoordinator as gc

print("hello from the script")
t = np.linspace(0, 2 * np.pi, 60)
paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, {{z}} * (i + 1))) for i in range(5)]
gc.preview(paths)
gcode = gc.GCode(paths, machine="{A1_MINI}")
{{tail}}
'''


class CheckTest(MachineTestBase):
    def check(self, *args, z=0.2, tail=""):
        with open("script.py", "w") as f:
            f.write(SCRIPT.format(z=z, tail=tail))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["check", "script.py", *args])
        return status, out.getvalue(), err.getvalue()

    def test_text(self):
        status, out, err = self.check()
        self.assertEqual(status, 0)
        self.assertIn("script.py: 1 GCode", out)
        self.assertIn("size      19.986 x 19.993 x 0.8 mm  (x -9.986..10, y -9.996..9.996, z 0.2..1)", out)
        self.assertIn("warnings  none", out)
        self.assertTrue(out.rstrip().endswith("OK"))
        self.assertIn("hello from the script", err)           # the script's output is kept apart
        self.assertNotIn("hello", out)

    def test_json_and_images(self):
        status, out, _ = self.check("--json", "--images", "img", z=0.35)
        self.assertEqual(status, 0)                            # warnings only
        data = json.loads(out)
        r = data["gcodes"][0]
        self.assertEqual((data["ok"], data["script_error"]), (True, None))
        self.assertEqual([w["code"] for w in r["warnings"]], ["layer_too_thick"])
        self.assertEqual(r["images"], [os.path.join("img", f"script_{v}.png") for v in ("iso", "top", "front")])
        for f in r["images"]:
            self.assertTrue(os.path.getsize(f) > 0)

    def test_errors(self):
        status, out, _ = self.check(tail="raise RuntimeError('boom')")
        self.assertEqual(status, 1)
        self.assertIn("size      19.986", out)                  # the GCode made before is reported
        self.assertIn("RuntimeError: boom", out)
        self.assertIn('script.py", line 10', out)
        self.assertNotIn("runpy", out)
        self.assertTrue(out.rstrip().endswith("NOT OK"))
        status, out, _ = self.check("--json", z=40)
        data = json.loads(out)
        self.assertEqual((status, data["ok"]), (1, False))
        self.assertEqual(data["gcodes"][0]["errors"][0]["code"], "outside_printable_area")

    def test_no_gcode_and_usage(self):
        with open("plain.py", "w") as f:
            f.write("x = 1\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["check", "plain.py"]), 1)
        self.assertIn("the script made no gc.GCode", out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                cli.main(["check", "object.gcode"])
