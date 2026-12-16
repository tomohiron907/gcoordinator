"""GCode refuses to write moves the printer cannot make (A1 mini: X/Y 0..180, Z up to 180)."""

import unittest

import numpy as np

import gcoordinator as gc

from test_machines import A1_MINI, MachineTestBase


def ring(radius, z, cx=0.0, cy=0.0):
    t = np.linspace(0, 2 * np.pi, 30)
    return gc.Path(cx + radius * np.cos(t), cy + radius * np.sin(t), np.full_like(t, z))


class PrintableAreaTest(MachineTestBase):
    def gcode(self, paths, **kwargs):
        return gc.GCode(paths, machine=A1_MINI, **kwargs).to_string()

    def assert_refused(self, paths, *words, **kwargs):
        with self.assertRaises(gc.PrintableAreaError) as cm:
            self.gcode(paths, **kwargs)
        for w in words:
            self.assertIn(w, str(cm.exception))
        return str(cm.exception)

    def test_inside_is_fine(self):
        self.gcode([ring(89, 0.2), ring(10, 179.9)])     # up to the edges of the bed and the height

    def test_outside_the_bed(self):
        msg = self.assert_refused([ring(10, 0.2), ring(95, 0.4)], "path 1, point 0",
                                  "outside the printable area", "X185.000", "x 95.000",
                                  "X 0..180, Y 0..180", "No G-code was written")
        self.assertIn("more point(s)", msg)

    def test_origin_moves_the_object(self):
        self.gcode([ring(30, 0.2)], settings={"origin": [50, 50]})
        self.assert_refused([ring(60, 0.2)], "outside the printable area", settings={"origin": [50, 50]})

    def test_z_at_or_below_the_bed(self):
        self.assert_refused([ring(10, 0.0)], "Z is at or below the bed")
        self.assert_refused([ring(10, -0.2)], "Z must be > 0")

    def test_above_the_printable_height(self):
        self.assert_refused([ring(10, 180.2)], "above the printable height (180 mm)")

    def test_travel_is_checked(self):
        a, b = ring(10, 0.2), ring(10, 0.4)
        a.travel_path = ([100], [0], [1])
        self.assert_refused([a, b], "the travel after path 0", "outside the printable area")
        # the z hop lifts the travel above the printable height
        top, top2 = ring(10, 179.8), ring(10, 179.9)
        self.gcode([top, top2])
        self.assert_refused([top, top2], "travel after path 0", "printable height",
                            settings={"z_hop": True, "retraction_minimum_travel": 0})
        # a travel too short to lift the nozzle stays below it
        self.gcode([top, top2], settings={"z_hop": True})

    def test_round_bed(self):
        g = gc.GCode([ring(80, 0.2)], machine=A1_MINI)
        t = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        g.machine.printable_area = list(zip(90 + 85 * np.cos(t), 90 + 85 * np.sin(t)))
        g.to_string()                                    # the ring fits in the round bed
        g = gc.GCode([gc.Path([80, 85], [80, 85], [0.2, 0.2])], machine=A1_MINI)
        g.machine.printable_area = list(zip(90 + 85 * np.cos(t), 90 + 85 * np.sin(t)))
        with self.assertRaisesRegex(gc.PrintableAreaError, "not a rectangle"):
            g.to_string()                                # in the bounding box, outside the circle

    def test_larger_custom_machine(self):
        # the way out when a printer really reaches further: a machine.json
        self.write_machine_json("Big A1 mini", {"inherits": A1_MINI, "bed_size": [250, 250]})
        gc.GCode([ring(110, 0.2)], machine="Big A1 mini").to_string()


if __name__ == "__main__":
    unittest.main()
