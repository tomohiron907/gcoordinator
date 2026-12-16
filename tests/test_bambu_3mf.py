"""GCode.save("x.gcode.3mf"): the Bambu Lab print file."""

import hashlib
import json
import re
import zipfile

import numpy as np

import gcoordinator as gc

from test_machines import A1_MINI, MachineTestBase


def tube(layers=5):
    t = np.linspace(0, 2 * np.pi, 40)
    return [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2 * (i + 1)))
            for i in range(layers)]


class Bambu3mfTest(MachineTestBase):
    def write(self, paths=None, **kwargs):
        gcode = gc.GCode(paths or tube(), machine=A1_MINI, **kwargs)
        gcode.save("out.gcode.3mf")
        z = zipfile.ZipFile("out.gcode.3mf")
        self.addCleanup(z.close)
        return gcode, z

    def test_archive(self):
        _, z = self.write()
        names = set(z.namelist())
        for name in ("[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model",
                     "Metadata/plate_1.gcode", "Metadata/plate_1.gcode.md5",
                     "Metadata/slice_info.config", "Metadata/model_settings.config",
                     "Metadata/_rels/model_settings.config.rels", "Metadata/project_settings.config",
                     "Metadata/plate_1.json", "Metadata/plate_1.png", "Metadata/plate_1_small.png"):
            self.assertIn(name, names)
        gcode = z.read("Metadata/plate_1.gcode")
        self.assertEqual(z.read("Metadata/plate_1.gcode.md5").decode(),
                         hashlib.md5(gcode).hexdigest().upper())
        for png in ("Metadata/plate_1.png", "Metadata/plate_1_small.png", "Metadata/top_1.png"):
            self.assertTrue(z.read(png).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_printer_and_filament(self):
        _, z = self.write()
        info = z.read("Metadata/slice_info.config").decode()
        self.assertIn('key="printer_model_id" value="N1"', info)
        self.assertIn('key="nozzle_diameters" value="0.4"', info)
        self.assertRegex(info, r'<filament id="1" tray_info_idx="GF\w+" type="PLA"')
        settings = json.loads(z.read("Metadata/project_settings.config"))
        self.assertEqual(settings["printer_settings_id"], A1_MINI)
        self.assertEqual(settings["printer_model"], "Bambu Lab A1 mini")
        self.assertEqual(settings["curr_bed_type"], "Textured PEI Plate")
        self.assertNotIn("inherits", settings)
        # Bambu Connect refuses a file without Bambu Studio's project keys
        self.assertEqual(settings["print_compatible_printers"], [A1_MINI])
        for key in ("extruder_ams_count", "filament_nozzle_map", "nozzle_volume_type", "wall_sequence"):
            self.assertIn(key, settings)
        plate = json.loads(z.read("Metadata/plate_1.json"))
        self.assertEqual(plate["bed_type"], "textured_plate")
        np.testing.assert_allclose(plate["bbox_all"], [80, 80, 100, 100], atol=0.05)   # bed center 90, 90

    def test_gcode_blocks_and_layers(self):
        gcode, z = self.write(tube(5))
        text = z.read("Metadata/plate_1.gcode").decode()
        self.assertTrue(text.startswith("; HEADER_BLOCK_START\n"))
        self.assertIn("; total layer number: 5\n", text)
        for block in ("HEADER_BLOCK_END", "CONFIG_BLOCK_START", "CONFIG_BLOCK_END",
                      "EXECUTABLE_BLOCK_START"):
            self.assertIn(f"; {block}\n", text)
        self.assertTrue(text.endswith("M73 P100 R0\n; EXECUTABLE_BLOCK_END\n"))
        self.assertEqual(re.findall(r"^M73 L(\d+)$", text, re.M), ["1", "2", "3", "4", "5"])
        self.assertEqual(re.findall(r"^M991 S0 P(\d+)", text, re.M), ["0", "1", "2", "3", "4"])
        # the moves are those of the plain G-code
        moves = [l for l in text.splitlines() if l.startswith(("G0", "G1"))]
        plain = [l for l in gcode.to_string().splitlines() if l.startswith(("G0", "G1"))]
        self.assertEqual(moves, plain)

    def test_plain_gcode_unchanged(self):
        text = gc.GCode(tube(), machine=A1_MINI).to_string()
        self.assertNotIn("M991", text)
        self.assertNotIn("HEADER_BLOCK", text)

    def test_only_bambu_printers(self):
        gcode = gc.GCode(tube(), machine=A1_MINI)
        gcode.machine.machine.pop("model_id")
        with self.assertRaises(ValueError) as cm:
            gcode.save("out.gcode.3mf")
        self.assertIn("Bambu Lab printers", str(cm.exception))

    def test_extension(self):
        with self.assertRaises(ValueError) as cm:
            gc.GCode(tube(), machine=A1_MINI).save("out.3mf")
        self.assertIn(".gcode.3mf", str(cm.exception))

    def test_printable_volume_is_checked(self):
        with self.assertRaises(gc.PrintableAreaError):
            gc.GCode([gc.Path([0, 100], [0, 0], [0.2, 0.2])], machine=A1_MINI).save("out.gcode.3mf")
