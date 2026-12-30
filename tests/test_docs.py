"""
The code examples of the guide (gcoordinator/llms.txt), the README and the
documentation (docs/) run. People and coding agents copy them, so they must
stay correct.

Each document's python blocks run in order in one namespace, like a reader
following it; a json block is written to settings.json before the next block.
"""

import contextlib
import io
import json
import os
import re
import textwrap
import unittest
import warnings

import gcoordinator as gc
from gcoordinator import __main__ as cli

from test_machines import A1_MINI, MachineTestBase

ROOT = os.path.join(os.path.dirname(__file__), "..")


def blocks(path):
    text = open(path, encoding="utf-8").read()
    if path.endswith(".rst"):
        pattern = r"^\.\. code-block:: (python|JSON|json)\n(?:[ \t]+:.*\n)*\n((?:[ \t]+.*\n|[ \t]*\n)+)"
        flags = re.M
    else:
        pattern, flags = r"```(python|json)\n(.*?)```", re.S
    for m in re.finditer(pattern, text, flags):
        yield m.group(1).lower(), textwrap.dedent(m.group(2)), text[:m.start()].count("\n") + 2


DOC_PAGES = ["docs/index.rst"] + [
    f"docs/tutorials/{name}.rst" for name in (
        "first_print", "tutorial_1", "tutorial_2", "tutorial_3", "tutorial_4", "tutorial_5",
        "tutorial_6", "infill", "transform", "travel", "checking", "non_planar", "bambu")]


class DocExamplesTest(MachineTestBase):
    def setUp(self):
        super().setUp()
        old = os.environ.get("GCOORDINATOR_EXPORT_FILE")
        os.environ["GCOORDINATOR_EXPORT_FILE"] = os.path.join(self.work, "preview.msgpack")
        self.addCleanup(lambda: os.environ.pop("GCOORDINATOR_EXPORT_FILE", None) if old is None
                        else os.environ.__setitem__("GCOORDINATOR_EXPORT_FILE", old))

    def run_document(self, rel):
        path = os.path.join(ROOT, rel)
        namespace, ran = {}, 0
        for kind, code, line in blocks(path):
            if kind == "json":
                data = json.loads(code)
                if "machine" in data:
                    with open("settings.json", "w") as f:
                        json.dump(data, f)
                continue
            with self.subTest(f"{rel}:{line}"), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                exec(compile(code, f"{rel}:{line}", "exec"), namespace)
                ran += 1
        self.assertGreater(ran, 0)
        return namespace

    def test_guide(self):
        ns = self.run_document("gcoordinator/llms.txt")
        self.assertTrue(os.path.exists("out.gcode"))
        self.assertGreater(len(ns["paths"]), 0)

    def test_documentation(self):
        for rel in DOC_PAGES:
            with self.subTest(rel):
                ns = self.run_document(rel)
                if rel.endswith("non_planar.rst"):        # the page says the warnings go away
                    self.assertEqual(ns["gcode"].report()["warnings"], [])

    def test_readme(self):
        self.write_machine_json("Bambu Lab A1 mini 0.8 nozzle", {"inherits": A1_MINI, "nozzle_diameter": 0.8})
        for rel in ("README.md", "README.ja.md"):
            with self.subTest(rel):
                ns = self.run_document(rel)
                self.assertEqual(ns["gcode"].report()["warnings"], [])
                for name in ("vase.gcode", "vase.gcode.3mf"):
                    self.assertTrue(os.path.exists(name), name)
                    os.remove(name)


class GuideTest(unittest.TestCase):
    def test_guide_is_installed_text(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            gc.guide()
        self.assertIn("gc.Path(x, y, z, **settings)", out.getvalue())

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["guide"]), 0)
        self.assertTrue(out.getvalue().startswith("# gcoordinator"))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["nonsense"]), 2)

    def test_guide_lists_every_public_name(self):
        text = open(os.path.join(ROOT, "gcoordinator", "llms.txt"), encoding="utf-8").read()
        missing = [n for n in gc.__all__ if f"gc.{n}" not in text and f"`{n}`" not in text]
        self.assertEqual(missing, [], "public names the guide does not mention")
