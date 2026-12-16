"""Tests for gc.Path, its settings, sort_paths and the infill boundaries."""

import copy
import pickle
import unittest
import warnings

import numpy as np

import gcoordinator as gc
from gcoordinator.path import flatten


def square(z=0.2, size=10, offset=0.0):
    x = np.array([0, size, size, 0, 0], dtype=float) + offset
    y = np.array([0, 0, size, size, 0], dtype=float) + offset
    return gc.Path(x, y, np.full(5, z))


class PathCoordinatesTest(unittest.TestCase):
    def test_coords_follow_x_y_z(self):
        p = square()
        p.x = p.x * 3
        self.assertEqual(p.coords[2, 0], 30)
        self.assertEqual(p.end_coord[0], 0)
        self.assertEqual(p.start_coord.tolist(), [0, 0, 0.2])
        self.assertAlmostEqual(p.center[0], 12)

    def test_checks_the_points(self):
        with self.assertRaisesRegex(ValueError, "same length"):
            gc.Path([0, 1, 2], [0, 1], [0, 0, 0])
        with self.assertRaisesRegex(ValueError, "at least 2 points"):
            gc.Path([0], [0], [0])
        with self.assertRaisesRegex(ValueError, "1-D"):
            gc.Path([[0, 1]], [[0, 1]], [[0, 1]])

    def test_lists_are_converted(self):
        p = gc.Path([0, 1], [0, 1], [0.2, 0.2])
        self.assertEqual(p.x.dtype, float)
        self.assertEqual(len(p), 2)


class PathSettingsTest(unittest.TestCase):
    def test_keyword_and_attribute(self):
        p = gc.Path([0, 1], [0, 0], [0.2, 0.2], print_speed=30)
        p.fan_speed = 50
        self.assertEqual(p.settings, {"print_speed": 30, "fan_speed": 50})
        self.assertEqual(p.print_speed, 30)
        self.assertIsNone(p.nozzle_temperature)
        p.print_speed = None
        self.assertEqual(p.settings, {"fan_speed": 50})

    def test_typos_are_errors(self):
        with self.assertRaisesRegex(AttributeError, "did you mean 'print_speed'"):
            gc.Path([0, 1], [0, 0], [0.2, 0.2], print_sped=30)
        p = square()
        with self.assertRaisesRegex(AttributeError, "did you mean 'print_speed'"):
            p.print_sped = 30
        with self.assertRaises(AttributeError):
            p.no_such_thing

    def test_object_values_are_refused(self):
        for name in ("nozzle_diameter", "filament_diameter", "x_origin"):
            with self.assertRaisesRegex(AttributeError, "whole object"):
                gc.Path([0, 1], [0, 0], [0.2, 0.2], **{name: 1})

    def test_values_are_checked(self):
        with self.assertRaisesRegex(gc.SettingsError, "greater than 0"):
            square().print_speed = -1
        with self.assertRaisesRegex(gc.SettingsError, "True or False"):
            square().retraction = 1
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            square().print_speed = 3000
        self.assertTrue(any("mm/min" in str(x.message) for x in w))

    def test_per_point_values(self):
        p = square()
        p.print_speed = np.linspace(10, 50, 5)
        self.assertEqual(p.print_speed.tolist(), [10, 20, 30, 40, 50])
        with self.assertRaisesRegex(gc.SettingsError, "one value per point"):
            p.print_speed = [10, 20, 30, 40]
        with self.assertRaisesRegex(gc.SettingsError, "greater than 0"):
            p.extrusion_multiplier = [1, 1, 0, 1, 1]
        with self.assertRaisesRegex(gc.SettingsError, "must be a number"):
            p.fan_speed = [10, 20, 30, 40, 50]

    def test_travel_path(self):
        p = square()
        p.travel_path = ([1, 2], [3, 4], [5, 5])
        self.assertEqual(p.travel_path[0].tolist(), [1, 2])
        with self.assertRaises(gc.SettingsError):
            p.travel_path = ([1, 2], [3], [5, 5])
        self.assertIsInstance(p.travel_path, gc.Travel)       # (x, y, z) becomes a Travel

    def test_travel(self):
        t = gc.Travel([0, 10], [0, 5], [3, 3])
        self.assertEqual(t.coords.tolist(), [[0, 0, 3], [10, 5, 3]])
        x, y, z = t
        self.assertEqual(z.tolist(), [3, 3])
        self.assertEqual(gc.Travel(1, 2, 3).coords.tolist(), [[1, 2, 3]])   # one point is fine
        p = square()
        p.travel_path = t
        self.assertIs(p.travel_path, t)
        self.assertEqual(pickle.loads(pickle.dumps(p)).travel_path.x.tolist(), [0, 10])
        with self.assertRaisesRegex(ValueError, "same length"):
            gc.Travel([0, 1], [0], [3, 3])
        with self.assertRaisesRegex(gc.SettingsError, "a Path is printed"):
            p.travel_path = square()

    def test_travel_is_not_printed(self):
        t = gc.Travel([0, 10], [0, 5], [3, 3])
        for paths in ([square(), t], t):
            with self.assertRaisesRegex(TypeError, "travel_path"):
                flatten(paths)               # GCode, sort_paths and preview read paths with it
            with self.assertRaisesRegex(TypeError, "travel_path"):
                gc.sort_paths(paths)

    def test_transform_travel(self):
        t = gc.Travel([0, 10], [0, 0], [3, 3])
        self.assertEqual(gc.Transform.move(t, x=1, z=1).coords.tolist(), [[1, 0, 4], [11, 0, 4]])
        np.testing.assert_allclose(gc.Transform.rotate(t, np.pi / 2).coords, [[0, 0, 3], [0, 10, 3]],
                                   atol=1e-12)
        with self.assertRaises(TypeError):
            gc.Transform.offset(t, 1)
        # a Path's travel_path moves with it
        p = square()
        p.travel_path = t
        moved = gc.Transform.move(p, x=5)
        self.assertEqual(moved.travel_path.x.tolist(), [5, 15])
        self.assertEqual(p.travel_path.x.tolist(), [0, 10])          # the original is unchanged

    def test_copy_and_pickle(self):
        p = gc.Path([0, 1], [0, 0], [0.2, 0.2], print_speed=30)
        for q in (copy.deepcopy(p), pickle.loads(pickle.dumps(p))):
            self.assertEqual(q.settings, {"print_speed": 30})
            self.assertEqual(q.x.tolist(), [0, 1])


class SortAndFlattenTest(unittest.TestCase):
    def test_flatten_nested_lists(self):
        a, b, c = square(), square(0.4), square(0.6)
        self.assertEqual(flatten([a, [b, (c,)]]), [a, b, c])
        with self.assertRaises(TypeError):
            flatten([a, None])

    def test_sort_paths(self):
        first = gc.Path([0, 1], [0, 0], [0, 0])
        far = gc.Path([100, 101], [0, 0], [0, 0])
        near = gc.Path([2, 3], [0, 0], [0, 0])
        self.assertEqual(gc.sort_paths([first, far, near]), [first, near, far])
        self.assertEqual(gc.sort_paths([]), [])

    def test_list_iterates_many_times(self):
        paths = gc.Infill.line(square(size=20), infill_distance=2)
        self.assertIsInstance(paths, list)
        self.assertEqual(len(list(paths)), len(list(paths)))


class InfillBoundaryTest(unittest.TestCase):
    def test_hole_stays_empty(self):
        t = np.linspace(0, 2 * np.pi, 80)
        z = np.full_like(t, 0.2)
        outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z)
        hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z)
        for infill in (gc.Infill.gyroid([outer, hole], infill_distance=4),
                       gc.Infill.line([outer, hole], infill_distance=2)):
            r = np.hypot(np.concatenate([p.x for p in infill]), np.concatenate([p.y for p in infill]))
            self.assertGreater(r.min(), 9.9)
            self.assertLess(r.max(), 30.01)



class SortPathsTest(unittest.TestCase):
    def lines(self):
        # three horizontal lines, all drawn left to right
        return [gc.Path([0, 10], [y, y], [0.2, 0.2]) for y in (0, 1, 2)]

    def test_order_only(self):
        a, b, c = self.lines()
        self.assertEqual(gc.sort_paths([a, c, b]), [a, b, c])        # the same objects

    def test_reverse_zigzags(self):
        out = gc.sort_paths(self.lines(), reverse=True)
        self.assertEqual([p.start_coord[0] for p in out], [0, 10, 0])
        self.assertEqual([p.end_coord[0] for p in out], [10, 0, 10])

    def test_reverse_keeps_settings(self):
        a, b, c = self.lines()
        b.print_speed = np.array([20.0, 99.0])          # segment 0 at 20 mm/s; the last value is unused
        b.fan_speed = 50
        c3 = gc.Path([0, 5, 10], [2, 2, 2], [0.2, 0.2, 0.2], extrusion_multiplier=[1.0, 2.0, 9.0])
        out = gc.sort_paths([a, b, c3], reverse=True)
        self.assertEqual(out[1].x.tolist(), [10, 0])
        self.assertEqual(out[1].fan_speed, 50)
        np.testing.assert_array_equal(out[1].print_speed, [20.0, 99.0])
        # c3 reversed: its segments 10->5 and 5->0 had multipliers 2 and 1
        self.assertEqual(out[2].x.tolist(), [0, 5, 10])
        np.testing.assert_array_equal(out[2].extrusion_multiplier, [1.0, 2.0, 9.0])
        rev = gc.path._reversed(c3)
        self.assertEqual(rev.x.tolist(), [10, 5, 0])
        np.testing.assert_array_equal(rev.extrusion_multiplier, [2.0, 1.0, 9.0])

    def test_infill_lines_alternate(self):
        square = gc.Path([-10, 10, 10, -10, -10], [-10, -10, 10, 10, -10], [0.2] * 5)
        lines = gc.Infill.line(square, infill_distance=1, angle=0)
        travel = sum(np.linalg.norm(lines[i + 1].start_coord - lines[i].end_coord)
                     for i in range(len(lines) - 1))
        self.assertLess(travel, 1.5 * len(lines))      # about one line spacing per travel


if __name__ == "__main__":
    unittest.main()
