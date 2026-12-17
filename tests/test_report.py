"""GCode.report(): a JSON-ready summary of what the G-code would print."""

import json

import numpy as np

import gcoordinator as gc

from test_machines import A1_MINI, MachineTestBase


def tube(layers=10, radius=10, lh=0.2):
    t = np.linspace(0, 2 * np.pi, 60)
    return [gc.Path(radius * np.cos(t), radius * np.sin(t), np.full_like(t, (i + 1) * lh))
            for i in range(layers)]


class ReportTest(MachineTestBase):
    def test_summary(self):
        r = gc.GCode(tube(), machine=A1_MINI).report()
        json.dumps(r)                                       # JSON-ready
        self.assertEqual(r["schema"], 1)
        self.assertEqual(r["machine"], A1_MINI)
        self.assertEqual((r["paths"], r["points"], r["layers"]), (10, 600, 10))
        np.testing.assert_allclose(r["size"], [20, 20, 1.8], atol=0.05)
        np.testing.assert_allclose(r["bbox"]["max"], [10, 10, 2.0], atol=0.05)
        self.assertGreater(r["time_s"], 0)
        self.assertGreater(r["filament_mm"], 0)
        self.assertGreater(r["filament_g"], 0)
        self.assertEqual((r["errors"], r["warnings"], r["ok"]), ([], [], True))

    def test_outside_is_an_error_not_an_exception(self):
        paths = tube(radius=120)
        gcode = gc.GCode(paths, machine=A1_MINI)
        r = gcode.report()
        self.assertFalse(r["ok"])
        e = r["errors"][0]
        self.assertEqual((e["code"], e["path"], e["point"]), ("outside_printable_area", 0, 0))
        self.assertGreater(e["count"], 1)
        self.assertIn("outside the printable area", e["message"])
        with self.assertRaises(gc.PrintableAreaError):
            gcode.to_string()

    def test_volumetric_speed_is_a_warning(self):
        paths = tube()
        paths[3].print_speed = 1000
        w = gc.GCode(paths, machine=A1_MINI).report()["warnings"]
        self.assertEqual([(x["code"], x["path"]) for x in w], [("volumetric_speed", 3)])
