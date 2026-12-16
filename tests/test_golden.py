"""
Golden G-code files: the whole G-code of a few objects, compared byte for byte.

They catch any unintended change of the output during refactoring. When the
output is meant to change, regenerate them and review the diff:

    GCOORDINATOR_UPDATE_GOLDEN=1 python -m unittest test_golden
"""

import os
import unittest

import numpy as np

import gcoordinator as gc

from test_machines import A1_MINI, MachineTestBase

GOLDEN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden")


def circle(radius, z, n=40, cx=0.0, cy=0.0):
    a = np.linspace(0, 2 * np.pi, n)
    return cx + radius * np.cos(a), cy + radius * np.sin(a), np.full_like(a, z)


def cylinder_with_gyroid():
    paths = []
    for layer in range(3):
        wall = gc.Path(*circle(20, (layer + 1) * 0.2))
        paths.append(wall)
        paths.append(gc.Infill.gyroid(wall, infill_distance=5))
    return paths


def plate_with_hole():
    paths = []
    for layer in range(2):
        z = (layer + 1) * 0.2
        outer = gc.Path(*circle(25, z))
        hole = gc.Path(*circle(8, z))
        paths += [outer, hole]
        boundary = gc.PathList([outer, hole])
        paths.append(gc.Infill.line(boundary, infill_distance=3, angle=np.pi / 4 + layer * np.pi / 2))
        paths.append(gc.Infill.grid(boundary, infill_distance=6))
        paths.append(gc.Infill.triangle(boundary, infill_distance=8))
        paths.append(gc.Infill.schwartz_p(boundary, infill_distance=6))
    return paths


def path_settings():
    x, y, z = circle(15, 0.2, n=12)
    n = len(x)
    paths = [
        gc.Path(x, y, z),
        gc.Path(x + 40, y, z, print_speed=20, extrusion_multiplier=1.5, fan_speed=50,
                nozzle_temperature=230),
        gc.Path(x, y + 40, z, segment_print_speed=np.linspace(10, 30, n),
                segment_extrusion_multiplier=np.linspace(0.5, 1.5, n), bed_temperature=70,
                travel_path=([30, 30], [50, 60], [2, 2])),
        gc.Path(x + 40, y + 40, z + 0.2, layer_height=0.4, retraction=False, z_hop=False),
        gc.Transform.offset(gc.Path(x, y, z + 0.2), 2),
    ]
    return paths


def gcode_text(paths, **kwargs):
    g = gc.GCode(paths, machine=A1_MINI, **kwargs)
    g.save("out.gcode")
    with open("out.gcode", encoding="utf-8", newline="") as f:
        return f.read()


CASES = {
    "cylinder_with_gyroid": lambda: gcode_text(cylinder_with_gyroid()),
    "plate_with_hole": lambda: gcode_text(plate_with_hole()),
    "path_settings": lambda: gcode_text(
        path_settings(), settings={"retraction": True, "z_hop": True, "print_speed": 40}),
}


class GoldenGCodeTest(MachineTestBase):
    def test_golden_files(self):
        update = os.environ.get("GCOORDINATOR_UPDATE_GOLDEN") == "1"
        for name, make in CASES.items():
            with self.subTest(name):
                text = make()
                path = os.path.join(GOLDEN_DIR, name + ".gcode")
                if update:
                    os.makedirs(GOLDEN_DIR, exist_ok=True)
                    with open(path, "w", encoding="utf-8", newline="\n") as f:
                        f.write(text)
                    continue
                with open(path, encoding="utf-8", newline="") as f:
                    expected = f.read()
                self.assertTrue(text == expected,
                                f"{name}: the G-code differs from {path} "
                                "(see the docstring of test_golden to update it)")


if __name__ == "__main__":
    unittest.main()
