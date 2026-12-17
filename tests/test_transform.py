"""Tests for gc.Transform and the settings of infill Paths."""

import unittest

import numpy as np

import gcoordinator as gc


def segment(**settings):
    return gc.Path([1, 2], [0, 0], [0.2, 0.2], **settings)


class TransformTest(unittest.TestCase):
    def test_move(self):
        p = gc.Transform.move(segment(), x=1, y=2, z=0.2)
        self.assertEqual(p.coords.tolist(), [[2, 2, 0.4], [3, 2, 0.4]])

    def test_rotate_counterclockwise_around_center(self):
        p = gc.Transform.rotate(segment(), np.pi / 2)
        np.testing.assert_allclose(p.coords, [[0, 1, 0.2], [0, 2, 0.2]], atol=1e-12)
        p = gc.Transform.rotate(segment(), np.pi, center=(1, 0))
        np.testing.assert_allclose(p.coords, [[1, 0, 0.2], [0, 0, 0.2]], atol=1e-12)

    def test_scale(self):
        p = gc.Transform.scale(segment(), 2)
        self.assertEqual(p.coords.tolist(), [[2, 0, 0.2], [4, 0, 0.2]])
        p = gc.Transform.scale(segment(), 2, 3, center=(1, 0))
        self.assertEqual(p.x.tolist(), [1, 3])
        p = gc.Transform.scale(gc.Path([0, 0], [1, 1], [0.2, 0.4]), 1, sz=2)
        self.assertEqual(p.z.tolist(), [0.4, 0.8])

    def test_offset_square(self):
        x = np.array([0, 10, 10, 0, 0], dtype=float)
        y = np.array([0, 0, 10, 10, 0], dtype=float)
        sq = gc.Path(x, y, np.full(5, 0.2))       # counterclockwise
        big = gc.Transform.offset(sq, 1)
        np.testing.assert_allclose(big.x, [-1, 11, 11, -1, -1])
        np.testing.assert_allclose(big.y, [-1, -1, 11, 11, -1])
        cw = gc.Path(x[::-1], y[::-1], np.full(5, 0.2))       # clockwise: grows the same
        big = gc.Transform.offset(cw, 1)
        np.testing.assert_allclose(big.x, [-1, -1, 11, 11, -1])
        np.testing.assert_allclose(big.y, [-1, 11, 11, -1, -1])
        small = gc.Transform.offset(cw, -1)
        np.testing.assert_allclose(small.x, [1, 1, 9, 9, 1])
        line = gc.Transform.offset(gc.Path([0, 10], [0, 0], [0.2, 0.2]), 1)   # open: to the right
        np.testing.assert_allclose(line.y, [-1, -1])

    def test_settings_are_kept(self):
        p = segment(print_speed=10, fan_speed=0)
        for q in (gc.Transform.move(p, x=1), gc.Transform.rotate(p, 1), gc.Transform.scale(p, 2),
                  gc.Transform.offset(p, 1)):
            self.assertEqual(q.settings, {"print_speed": 10, "fan_speed": 0})
        self.assertIsNot(gc.Transform.move(p).settings, p.settings)

    def test_lists_keep_their_shape(self):
        a, b, c = segment(), segment(), segment()
        out = gc.Transform.move([a, [b, c]], x=1)
        self.assertEqual(len(out), 2)
        self.assertEqual(len(out[1]), 2)
        self.assertEqual(out[1][0].x.tolist(), [2, 3])
        with self.assertRaises(TypeError):
            gc.Transform.move("wall", x=1)


class InfillSettingsTest(unittest.TestCase):
    def test_settings_are_set_on_every_infill_path(self):
        t = np.linspace(0, 2 * np.pi, 40)
        wall = gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2))
        for infill in (gc.Infill.gyroid(wall, spacing=3, print_speed=60),
                       gc.Infill.grid(wall, spacing=3, print_speed=60)):
            self.assertTrue(infill)
            self.assertTrue(all(p.settings == {"print_speed": 60} for p in infill))
        with self.assertRaises(AttributeError):
            gc.Infill.line(wall, spacing=3, print_sped=60)


if __name__ == "__main__":
    unittest.main()
