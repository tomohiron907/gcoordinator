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


def ring(z, r=10, cx=0.0, n=60):
    t = np.linspace(0, 2 * np.pi, n)
    return gc.Path(cx + r * np.cos(t), r * np.sin(t), np.full_like(t, z))


class LineThicknessTest(MachineTestBase):
    """The lines are measured against what is printed before them, flat layers or not."""

    def codes(self, paths, **kwargs):
        r = gc.GCode(paths, machine=A1_MINI).report(**kwargs)
        return {w["code"]: w for w in r["warnings"]}

    def test_layer_thickness(self):
        paths = tube(layers=5)
        t = gc.GCode(paths, machine=A1_MINI).layer_thickness()
        self.assertEqual([len(a) for a in t], [len(p.x) for p in paths])
        np.testing.assert_allclose(np.concatenate(t), 0.2, atol=1e-9)

    def test_layer_spacing(self):
        w = self.codes(tube(lh=0.35))["layer_too_thick"]
        self.assertEqual((w["path"], w["thickness"], w["layer_height"]), (0, 0.35, 0.2))   # on the bed too
        self.assertIn("layer_height", w["message"])
        self.assertIn("layer_too_thin", self.codes(tube(lh=0.08)))
        self.assertEqual(self.codes(tube(lh=0.35), thickness_tolerance=0.8), {})

    def test_wall_sloping_in_over_older_layers(self):
        # out by 0.16 mm a layer, then back in: going in, each layer rests on the edge of the
        # one below, over cells last printed at the same radius many layers lower
        radii = [10 + 0.16 * i for i in range(15)] + [10 + 0.16 * (14 - i) for i in range(1, 15)]
        paths = [ring(0.2 * (k + 1), r, n=400) for k, r in enumerate(radii)]
        t = np.concatenate(gc.GCode(paths, machine=A1_MINI).layer_thickness())
        np.testing.assert_allclose(t, 0.2, atol=0.02)
        self.assertEqual(self.codes(paths), {})

    def test_floating_and_collision(self):
        self.assertEqual(self.codes([ring(5 + 0.2 * i) for i in range(1, 4)])["unsupported"]["path"], 0)
        reversed_ = self.codes(tube(layers=5)[::-1])
        self.assertEqual(reversed_["collision"]["path"], 1)

    def test_bridges_and_sparse_infill_are_fine(self):
        def towers(gap):
            out = [ring(0.2 * (i + 1), 2, cx) for i in range(10) for cx in (-gap / 2, gap / 2)]
            return out + [gc.Path([-gap / 2, gap / 2], [0, 0], [2.2, 2.2])]
        self.assertEqual(self.codes(towers(10)), {})
        self.assertIn("unsupported", self.codes(towers(20)))
        self.assertEqual(self.codes(towers(20), max_bridge=20), {})
        paths = []
        for i in range(6):
            z = 0.2 * (i + 1)
            paths += [ring(z, 20), ring(z, 19.6)]
            paths += gc.Infill.line(ring(z, 19.4), spacing=3, angle=np.pi / 4 + (i % 2) * np.pi / 2)
            paths += gc.Infill.gyroid(ring(z, 19.4), spacing=3)
        self.assertEqual(self.codes(paths), {})

    def test_non_planar(self):
        x = np.linspace(-8, 8, 120)
        paths = [gc.Path(x, np.full_like(x, y), 0.2 + 0.2 * i * (1 + np.sin(x / 3)) / 2 + 0.2 * i,
                         print_speed=50)
                 for i in range(6) for y in np.arange(-6, 6.01, 0.4)]
        self.assertIn("layer_too_thick", self.codes(paths))
        gcode = gc.GCode(paths, machine=A1_MINI)
        for path, t in zip(paths, gcode.layer_thickness()):
            path.layer_height = t
        self.assertEqual(self.codes(paths), {})
