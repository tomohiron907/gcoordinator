"""gc.save_image(): PNG images of the printed lines."""

import os
import struct
import tempfile
import unittest
import zlib

import numpy as np

import gcoordinator as gc


def read_png(file_path):
    """(h, w, 4) array of a PNG written by gcoordinator (8-bit RGBA, filter 0)."""
    data = open(file_path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat = 8, b""
    w = h = None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, 1 + 4 * w)
    return raw[:, 1:].reshape(h, w, 4)


def tube(layers=10, r=10):
    t = np.linspace(0, 2 * np.pi, 80)
    return [gc.Path(r * np.cos(t), r * np.sin(t), np.full_like(t, 0.2 * (i + 1))) for i in range(layers)]


class SaveImageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def file(self, name):
        return os.path.join(self.dir.name, name)

    def test_views(self):
        for view in ("iso", "top", "front", "side"):
            info = gc.save_image(tube(), self.file(f"{view}.png"), view=view, size=200)
            img = read_png(info["file"])
            self.assertEqual(img.shape, (200, 200, 4))
            self.assertEqual(info["view"], view)
            self.assertTrue((img[:, :, 3] == 255).all())                 # an opaque background
            self.assertGreater((img[:, :, :3] == 0x1E).all(axis=2).mean(), 0.5)   # dark grey, as in the preview
            self.assertTrue((img[:, :, :3] > 150).all(axis=2).any())     # light grey lines (white, lit)
            self.assertEqual(info["grid_mm"], None if view == "iso" else 1.0)     # 20 mm wide

    def test_top_view_scale(self):
        info = gc.save_image(tube(r=10), self.file("top.png"), view="top", size=400, grid=False)
        img = read_png(info["file"])
        self.assertAlmostEqual(info["mm_per_pixel"], 20 / 360, places=3)
        self.assertTrue((img[200, 200, :3] == 0x1E).all())               # the inside of the ring
        self.assertTrue((img[200, 18:26, :3] != 0x1E).any())             # its wall, at the edge

    def test_z_range_and_gcode_and_transparent(self):
        paths = tube()
        paths[-1] = gc.Path(paths[-1].x * 2, paths[-1].y * 2, paths[-1].z)    # a wider top ring
        full = gc.save_image(paths, self.file("a.png"), view="top", grid=False)
        one = gc.save_image(paths, self.file("b.png"), view="top", z_range=(0.2, 0.2), grid=False,
                            background=None)
        self.assertGreater(full["mm_per_pixel"], one["mm_per_pixel"])   # without the top ring
        self.assertEqual(read_png(one["file"])[0, 0, 3], 0)               # transparent
        with self.assertRaisesRegex(ValueError, "no line is between z 5 and 6"):
            gc.save_image(paths, self.file("c.png"), z_range=(5, 6))
        with self.assertRaisesRegex(ValueError, "z_range is"):
            gc.save_image(paths, self.file("c.png"), z_range=1.0)

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "view must be one of"):
            gc.save_image(tube(), self.file("a.png"), view="left")
        with self.assertRaisesRegex(ValueError, "must end in .png"):
            gc.save_image(tube(), self.file("a.jpg"))
        with self.assertRaisesRegex(ValueError, "#RRGGBB"):
            gc.save_image(tube(), self.file("a.png"), background="white")


if __name__ == "__main__":
    unittest.main()
