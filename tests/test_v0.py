"""Code written for gcoordinator 0.x fails with an error that says what changed."""

import json
import os
import tempfile
import unittest
import warnings

import numpy as np

import gcoordinator as gc

from test_machines import A1_MINI, MachineTestBase, cylinder

CHANGED = "changed in gcoordinator 1.0"


def segment():
    return gc.Path([0, 1], [0, 0], [0.2, 0.2])


class V0ErrorsTest(MachineTestBase):
    def assert_explains(self, exc_type, fn, *words):
        with self.assertRaises(exc_type) as cm:
            fn()
        text = str(cm.exception)
        self.assertIn(CHANGED, text)
        for w in words:
            self.assertIn(w, text)

    def test_removed_module_names(self):
        self.assert_explains(AttributeError, lambda: gc.PathList([]), "plain list", "sort_paths")
        self.assert_explains(AttributeError, lambda: gc.gui_export([]), "gc.preview")
        self.assert_explains(AttributeError, lambda: gc.gyroid_infill, "gc.Infill.gyroid")
        self.assert_explains(AttributeError, lambda: gc.line_infill, "gc.Infill.line")
        self.assert_explains(AttributeError, lambda: gc.load_settings("s.json"), "machine=", "mm/s")
        with self.assertRaises(AttributeError) as cm:
            gc.no_such_thing
        self.assertNotIn(CHANGED, str(cm.exception))
        self.assertFalse(hasattr(gc, "PathList"))

    def test_path(self):
        x = np.linspace(0, 1, 5)
        self.assert_explains(AttributeError, lambda: gc.Path(x, x, x, segment_print_speed=x),
                             "print_speed one value per point")
        p = segment()

        def set_segment_multiplier():
            p.segment_extrusion_multiplier = [1, 1]
        self.assert_explains(AttributeError, set_segment_multiplier, "extrusion_multiplier")
        self.assert_explains(AttributeError, lambda: gc.Path(x, x, x, rot=x), "multi-axis")
        self.assert_explains(AttributeError, lambda: p.tilt, "multi-axis")

    def test_transform(self):
        p = segment()
        self.assert_explains(AttributeError, lambda: gc.Transform.stretch(p, 2, 2, 1), "Transform.scale")
        self.assert_explains(AttributeError, lambda: gc.Transform.rotate_xy(p, 1), "negate the angle")
        self.assert_explains(AttributeError, lambda: gc.Transform.move_pathlist([p]), "Transform.move")
        self.assert_explains(TypeError, lambda: gc.Transform.move(p, x=1, yaw=0.5), "Transform.rotate")
        with self.assertRaises(TypeError) as cm:
            gc.Transform.move(p, x=1, w=2)
        self.assertNotIn(CHANGED, str(cm.exception))
        with self.assertRaises(AttributeError):
            gc.Transform.no_such_thing

    def test_gcode(self):
        g = gc.GCode(cylinder(layers=1), machine=A1_MINI)
        self.assert_explains(AttributeError, lambda: g.start_gcode("start.txt"), "start_gcode=")
        self.assert_explains(AttributeError, lambda: g.end_gcode("end.txt"), "end_gcode=")
        self.assert_explains(AttributeError, lambda: g.full_object, "gcode.paths")
        self.assert_explains(AttributeError, lambda: g.default_settings, "resolved.values")
        g2 = gc.GCode(cylinder(layers=1), machine=A1_MINI, start_gcode="; mine\n")
        self.assertTrue(g2.to_string().startswith("; mine\n"))

    def test_old_settings_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "old.json")
            with open(path, "w") as f:
                json.dump({"Print": {"speed": {"print_speed": 2400}}, "Hardware": {}}, f)
            self.assert_explains(gc.SettingsError, lambda: gc.Settings.load(path),
                                 "0.x", "mm/s", "\"machine\"")


if __name__ == "__main__":
    unittest.main()


class RenamedNamesTest(unittest.TestCase):
    """0.x names that were renamed still work, with a FutureWarning naming the new one."""

    def setUp(self):
        t = np.linspace(0, 2 * np.pi, 60)
        self.wall = gc.Path(20 * np.cos(t), 20 * np.sin(t), np.full_like(t, 0.4))

    def assert_renamed(self, old, new, call, expected):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = call()
        messages = [str(w.message) for w in caught if issubclass(w.category, FutureWarning)]
        self.assertTrue(any(f"'{old}' is now '{new}'" in m for m in messages), messages)
        self.assertTrue(all(w.filename == __file__ for w in caught), [w.filename for w in caught])
        if isinstance(expected, list):
            self.assertEqual([p.coords.tolist() for p in result], [p.coords.tolist() for p in expected])
        else:
            self.assertEqual(np.asarray(result).tolist(), np.asarray(expected).tolist())

    def test_infill_distance(self):
        for name in ("gyroid", "schwartz_p", "line", "grid", "triangle"):
            method = getattr(gc.Infill, name)
            with self.subTest(name):
                self.assert_renamed("infill_distance", "spacing",
                                    lambda: method(self.wall, infill_distance=4),
                                    method(self.wall, spacing=4))

    def test_value(self):
        self.assert_renamed("value", "iso_level", lambda: gc.Infill.gyroid(self.wall, spacing=4, value=0.3),
                            gc.Infill.gyroid(self.wall, spacing=4, iso_level=0.3))

    def test_custom_implicit(self):
        def f(X, Y, z):
            return np.sin(X) - Y / 5
        expected = gc.Infill.implicit(self.wall, f, grid_step=0.5)
        self.assert_renamed("Infill.custom_implicit()", "Infill.implicit()",
                            lambda: gc.Infill.custom_implicit(self.wall, f, resolution=0.5), expected)
        self.assert_renamed("equation_fn", "f",
                            lambda: gc.Infill.custom_implicit(self.wall, equation_fn=f, grid_step=0.5), expected)
        self.assert_renamed("resolution", "grid_step",
                            lambda: gc.Infill.custom_implicit(self.wall, f, resolution=0.5), expected)

    def test_old_argument_names_in_implicit(self):
        with self.assertRaisesRegex(TypeError, "takes grid_step, not resolution"):
            gc.Infill.implicit(self.wall, lambda X, Y, z: X, resolution=0.5)

    def test_start_end_coord(self):
        self.assert_renamed("start_coord", "start", lambda: self.wall.start_coord, self.wall.start)
        self.assert_renamed("end_coord", "end", lambda: self.wall.end_coord, self.wall.end)

    def test_new_names_do_not_warn(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            gc.Infill.gyroid(self.wall, spacing=4, iso_level=0.1)
            gc.Infill.implicit(self.wall, lambda X, Y, z: X - Y, grid_step=0.5)
            self.wall.start, self.wall.end
