"""
Tests for gc.Settings, the resolution of the settings in effect, and how the
resolved values reach the G-code (units, per path values, the user's Paths).

Uses the A1 mini profile tree of test_machines (no network access).
"""

import json
import os
import re
import unittest
import warnings

import numpy as np

import gcoordinator as gc
from gcoordinator.settings import Settings, SettingsError, resolve_settings

from test_machines import A1_MINI, MachineTestBase, cylinder, start_part


class SettingsObjectTest(unittest.TestCase):
    def test_values_and_validation(self):
        s = Settings(machine=A1_MINI, print_speed=60, origin={"x": 1, "y": 2}, retraction=True)
        self.assertEqual(s["print_speed"], 60)
        self.assertEqual(s["origin"], [1.0, 2.0])
        self.assertIn("retraction", s)
        self.assertNotIn("fan_speed", s)
        self.assertEqual(Settings(fan_speed=None).to_dict(), {})     # None = not set

        for bad in ({"fan_speed": 255}, {"print_speed": 0}, {"print_speed": "fast"},
                    {"retraction": 1}, {"origin": [1]}, {"nozzle_temperature": -1},
                    {"machine": ""}, {"layer_height": True}):
            with self.subTest(bad=bad), self.assertRaises(SettingsError):
                Settings(**bad)

    def test_unknown_and_printer_settings(self):
        with self.assertRaises(SettingsError) as cm:
            Settings(print_sped=60)
        self.assertIn("did you mean 'print_speed'", str(cm.exception))
        with self.assertRaises(SettingsError) as cm:
            Settings(nozzle_diameter=0.6)
        self.assertIn("comes from the printer", str(cm.exception))

    def test_speed_in_mm_per_min_warns(self):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            Settings(print_speed=3000)
        self.assertTrue(any("mm/s" in str(x.message) for x in w))

    def test_immutable_and_updated(self):
        s = Settings(machine=A1_MINI, print_speed=60)
        with self.assertRaises(AttributeError):
            s.print_speed = 10
        t = s.updated(print_speed=None, fan_speed=40)
        self.assertEqual(t.to_dict(), {"machine": A1_MINI, "fan_speed": 40})
        self.assertEqual(s["print_speed"], 60)

    def test_save_and_load(self):
        with tempfile_dir() as d:
            path = os.path.join(d, "settings.json")
            s = Settings(machine=A1_MINI, filament="Bambu PETG Basic", nozzle_temperature=245)
            s.save(path)
            self.assertEqual(Settings.load(path), s)
            with open(path, "w") as f:
                f.write("{not json")
            with self.assertRaises(SettingsError):
                Settings.load(path)

    def test_as_settings(self):
        self.assertEqual(gc.settings.as_settings({"print_speed": 30})["print_speed"], 30)
        self.assertEqual(gc.settings.as_settings(None).to_dict(), {})
        with self.assertRaises(TypeError):
            gc.settings.as_settings(42)
        self.assertEqual(gc.list_bed_types()[0], "Cool Plate")


class tempfile_dir:
    def __enter__(self):
        import tempfile
        self._d = tempfile.TemporaryDirectory()
        return self._d.name

    def __exit__(self, *exc):
        self._d.cleanup()


class ResolveTest(MachineTestBase):
    def test_sources(self):
        r = resolve_settings({"machine": A1_MINI, "print_speed": 60, "retraction_distance": 1.5})
        self.assertEqual(r.values["print_speed"], 60)
        self.assertEqual(r.sources["print_speed"], "settings")
        self.assertEqual(r.preset_values["print_speed"], 200)
        self.assertEqual(r.values["nozzle_temperature"], 220)
        self.assertEqual(r.sources["nozzle_temperature"], "filament preset (nozzle_temperature)")
        self.assertEqual(r.values["bed_temperature"], 65)
        self.assertEqual(r.sources["bed_temperature"], "filament preset (textured_plate_temp)")
        self.assertEqual(r.values["fan_speed"], 80)
        self.assertEqual(r.values["extrusion_multiplier"], 0.98)
        self.assertEqual(r.values["retraction"], False)
        self.assertEqual(r.sources["retraction"], "gcoordinator default")
        # the PLA preset leaves the retraction to the machine (nil), overridden here
        self.assertEqual(r.preset_values["retraction_distance"], 0.8)
        self.assertEqual(r.values["unretraction_distance"], 1.5)    # follows retraction_distance
        self.assertEqual((r.values["x_origin"], r.values["y_origin"]), (90, 90))
        self.assertEqual(r.sources["x_origin"], "machine (bed center)")
        self.assertEqual(r.max_volumetric_speed, 21)

    def test_filament_values(self):
        r = resolve_settings(machine=A1_MINI, filament="Bambu PETG Basic")
        self.assertEqual(r.values["nozzle_temperature"], 255)
        self.assertEqual(r.values["retraction_distance"], 0.4)     # filament_retraction_length
        self.assertEqual(r.values["extrusion_multiplier"], 0.95)
        self.assertEqual(r.max_volumetric_speed, 13)
        # Cool Plate: this PETG preset gives 0 (not for this plate): a warning, unless set
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            resolve_settings(machine=A1_MINI, filament="Bambu PETG Basic", bed_type="Cool Plate")
        self.assertTrue(any("no bed temperature" in str(x.message) for x in w))
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            r = resolve_settings({"machine": A1_MINI, "filament": "Bambu PETG Basic",
                                  "bed_type": "Cool Plate", "bed_temperature": 60})
        self.assertEqual(w, [])
        self.assertEqual(r.preset_values["bed_temperature"], 0)
        self.assertEqual(r.values["bed_temperature"], 60)

    def test_show(self):
        text = gc.show_settings({"machine": A1_MINI, "nozzle_temperature": 230})
        line = next(l for l in text.splitlines() if l.startswith("nozzle_temperature"))
        self.assertIn("230 °C", line)
        self.assertIn("settings", line)
        self.assertIn("(preset 220)", line)
        rows = resolve_settings(machine=A1_MINI).rows()
        self.assertEqual([r["key"] for r in rows[:3]], ["machine", "filament", "bed_type"])
        self.assertEqual(rows[1]["value"], "Bambu PLA Basic @BBL A1M")


class GCodeSettingsTest(MachineTestBase):
    def body(self, out):
        return out.split(";===== end of start gcode =====")[1].split(";===== end gcode:")[0]

    def test_units(self):
        paths = cylinder(layers=2)
        paths[0].print_speed = 25            # mm/s
        paths[0].fan_speed = 50              # %
        body = self.body(self.save(gc.GCode(paths, machine=A1_MINI)))
        self.assertIn("G1 F1500 X", body)    # 25 mm/s
        self.assertIn("M106 S128", body)     # 50 %
        self.assertIn("G0 F42000 X", body)   # travel 700 mm/s

    def test_travel_uses_the_settings_of_the_path_before_it(self):
        paths = cylinder(layers=2)
        paths[0].travel_speed = 100
        paths[1].travel_speed = 200          # the last path has no travel after it
        body = self.body(self.save(gc.GCode(paths, machine=A1_MINI)))
        self.assertIn("G0 F6000 X", body)
        self.assertNotIn("G0 F12000 X", body)

    def test_segment_speed(self):
        paths = cylinder(layers=1)
        paths[0].print_speed = np.linspace(10, 20, len(paths[0].x))
        body = self.body(self.save(gc.GCode(paths, machine=A1_MINI)))
        self.assertIn("G1 F600 X", body)     # 10 mm/s
        self.assertNotIn("G1 F12000 X", body)

    def test_per_point_layer_height(self):
        """The extrusion of each segment follows its layer_height (non-planar layers)."""
        def extrusion(layer_height):
            path = cylinder(layers=1)[0]
            path.layer_height = layer_height
            gcode = gc.GCode([path], machine=A1_MINI)
            return gcode._extrusion(path, gcode.path_settings(path))
        n = len(cylinder(layers=1)[0].x)
        np.testing.assert_allclose(extrusion(np.full(n, 0.2)), extrusion(0.2))
        heights = np.linspace(0.1, 0.3, n)
        np.testing.assert_allclose(extrusion(heights), extrusion(0.2) * heights[:-1] / 0.2)

    def test_paths_are_not_modified(self):
        paths = cylinder(layers=2)
        gc.GCode(paths, machine=A1_MINI).save("a.gcode")
        self.assertIsNone(paths[0].nozzle_temperature)
        # the same paths with other settings
        g = gc.GCode(paths, {"machine": A1_MINI, "nozzle_temperature": 230})
        self.assertEqual(g.path_settings(paths[0])["nozzle_temperature"], 230)
        self.assertIsNone(paths[0].nozzle_temperature)

    def test_path_value_wins_and_reverts(self):
        paths = cylinder(layers=3)
        paths[1].nozzle_temperature = 230
        paths[1].fan_speed = 0
        body = self.body(self.save(gc.GCode(paths, {"machine": A1_MINI})))
        temps = re.findall(r"^M104 S(\d+)", body, re.M)
        fans = re.findall(r"^M106 S(\d+)", body, re.M)
        self.assertEqual(temps, ["230", "220"])          # back to the default after path 1
        self.assertEqual(fans, ["204", "0", "204"])

    def test_first_path_temperature_is_used_for_heating(self):
        paths = cylinder(layers=2)
        paths[0].nozzle_temperature = 235
        paths[0].bed_temperature = 70
        out = self.save(gc.GCode(paths, machine=A1_MINI))
        start = start_part(out)
        self.assertIn("    M109 S235\n", start)              # nozzle_temperature_initial_layer
        self.assertIn("M190 S70;set bed temp", start)        # bed_temperature_initial_layer_single
        self.assertIn("M109 S220", start)                    # nozzle_temperature (other layers)
        self.assertIn("M104 S220", self.body(out))           # path 1 is back at the default

    def test_volumetric_speed_warning(self):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.save(gc.GCode(cylinder(layers=1), {"machine": A1_MINI, "print_speed": 300}))
        self.assertTrue(any("maximum volumetric speed" in str(x.message) for x in w))
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.save(gc.GCode(cylinder(layers=1), {"machine": A1_MINI, "print_speed": 100}))
        self.assertFalse(any("volumetric" in str(x.message) for x in w))

    def test_retraction_and_z_hop(self):
        body = self.body(self.save(gc.GCode(cylinder(layers=2), {
            "machine": A1_MINI, "retraction": True, "z_hop": True, "retraction_minimum_travel": 0})))
        # retract, lift by the machine's z_hop (0.4) over the end of layer 1 (z 0.2),
        # travel lifted to above the start of layer 2 (X/Y are the same, so only Z
        # is written), lower to layer 2 (z 0.4), unretract
        self.assertIn("G1 E-0.8\nG0 Z0.600\nG0 F42000 Z0.800\nG0 Z0.400\nG1 E0.8\n", body)
        self.assertNotIn("G91", body)

    def test_short_travels_are_not_retracted(self):
        # the layers start at the same X/Y: a travel of 0 mm, shorter than the default 1 mm
        settings = {"machine": A1_MINI, "retraction": True, "z_hop": True}
        body = self.body(self.save(gc.GCode(cylinder(layers=2), settings)))
        self.assertNotIn("G1 E-", body)
        self.assertNotIn("Z0.600", body)
        # a 5 mm travel is
        a = gc.Path([0, 10], [0, 0], [0.2, 0.2])
        b = gc.Path([10, 10], [5, 15], [0.2, 0.2])
        body = self.body(self.save(gc.GCode([a, b], settings)))
        self.assertIn("G1 E-0.8\n", body)
        # but not when retraction_minimum_travel is longer
        a.retraction_minimum_travel = 6       # a Path's travel settings are those of the travel after it
        body = self.body(self.save(gc.GCode([a, b], settings)))
        self.assertNotIn("G1 E-", body)
        self.assertEqual(gc.resolve_settings(settings).values["retraction_minimum_travel"], 1.0)

    def test_empty_object(self):
        with self.assertRaises(ValueError):
            gc.GCode([], machine=A1_MINI)


if __name__ == "__main__":
    unittest.main()
