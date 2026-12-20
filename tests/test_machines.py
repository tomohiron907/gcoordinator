"""
Tests for machine profiles (GCode(..., machine=...)), using the Bambu Lab A1 mini.

Run with:  python -m unittest discover tests

No network access is needed: a small copy of OrcaSlicer's A1 mini profile
structure is created on the fly (inherited common profiles, start/end G-code in
"include"d template files, the printer model holding the default bed type, the
default process, a PLA and a PETG preset made for the A1 mini, and
printer-independent presets of OrcaFilamentLibrary).

To also test against the real OrcaSlicer profiles, point
GCOORDINATOR_TEST_ORCA_PROFILES at OrcaSlicer's resources/profiles directory
of the indexed release (see tools/build_orca_index.py).
"""

import json
import os
import tempfile
import unittest
import warnings

import numpy as np

import gcoordinator as gc
from gcoordinator.machines import macro, orca, profile

A1_MINI = "Bambu Lab A1 mini 0.4 nozzle"
A1_MINI_02 = "Bambu Lab A1 mini 0.2 nozzle"

# Excerpts of the real A1 mini templates, with the same placeholders
A1_MINI_START = """;===== machine: A1 mini =========================
M1002 gcode_claim_action : 2
M104 S170
M140 S[bed_temperature_initial_layer_single]
M1002 set_filament_type:{filament_type[initial_no_support_extruder]}
M620 S[initial_no_support_extruder]A   ; switch material if AMS exist
    M109 S[nozzle_temperature_initial_layer]
{if (filament_type[initial_no_support_extruder] == "PLA") && (nozzle_diameter != 0.2)}
    M620.1 E F{flush_volumetric_speeds[initial_no_support_extruder]/2.4053*60} T220
{else}
    M620.1 E F{flush_volumetric_speeds[initial_no_support_extruder]/2.4053*60} T{flush_temperatures[initial_no_support_extruder]}
{endif}
    G1 E50 F{flush_volumetric_speeds[initial_no_support_extruder]/2.4053*60}
M621 S[initial_no_support_extruder]A
M190 S[bed_temperature_initial_layer_single];set bed temp
{if curr_bed_type=="Textured PEI Plate"}G29.1 Z{-0.02} ; for Textured PEI Plate{endif}
    G29 A1 X{first_layer_print_min[0]} Y{first_layer_print_min[1]} I{first_layer_print_size[0]} J{first_layer_print_size[1]}
M109 S{nozzle_temperature[initial_extruder]}
    G1 E10 F{outer_wall_volumetric_speed/2.4*60}
M104 S{nozzle_temperature_initial_layer[initial_extruder]}
"""
A1_MINI_END = """;===== date: 20231229 =====================
M400 ; wait for buffer to clear
G92 E0 ; zero the extruder
G1 E-0.8 F1800 ; retract
G1 Z{max_layer_z + 0.5} F900 ; lower z a little
M140 S0 ; turn off bed
M106 S0 ; turn off fan
M104 S0 ; turn off hotend
{if (max_layer_z + 100.0) < 180}G1 Z{max_layer_z + 100.0} F600{else}G1 Z180 F600{endif}
"""


def write_json(root, rel, data):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def make_profile_tree(root):
    m = "BBL/machine/"
    write_json(root, m + "fdm_machine_common.json", {
        "type": "machine", "name": "fdm_machine_common", "instantiation": "false",
        "machine_start_gcode": "; generic start (must be replaced by the A1 mini template)\n",
        "machine_end_gcode": "; generic end\n",
    })
    write_json(root, m + "fdm_bbl_3dp_001_common.json", {
        "type": "machine", "name": "fdm_bbl_3dp_001_common", "inherits": "fdm_machine_common",
        "instantiation": "false", "printable_area": ["0x0", "256x0", "256x256", "0x256"],
    })
    write_json(root, m + "Bambu Lab A1 mini.json", {
        "type": "machine_model", "name": "Bambu Lab A1 mini", "model_id": "N1",
        "default_bed_type": "Textured PEI Plate",
    })
    for which, text in (("machine_start_gcode", A1_MINI_START), ("machine_end_gcode", A1_MINI_END)):
        write_json(root, m + f"Bambu Lab A1 mini 0.4 nozzle template {which}.json", {
            "type": "machine", "name": f"Bambu Lab A1 mini 0.4 nozzle template {which}",
            "instantiation": "false", which: text,
        })
    write_json(root, m + "Bambu Lab A1 mini 0.4 nozzle.json", {
        "type": "machine", "name": A1_MINI, "inherits": "fdm_bbl_3dp_001_common",
        "instantiation": "true", "printer_model": "Bambu Lab A1 mini",
        "nozzle_diameter": ["0.4"],
        "printable_area": ["0x0", "180x0", "180x180", "0x180"], "printable_height": "180",
        "retraction_length": ["0.8"], "z_hop": ["0.4"],
        "default_filament_profile": ["Bambu PLA Basic @BBL A1M"],
        "default_print_profile": "0.20mm Standard @BBL A1M",
        "include": [
            "Bambu Lab A1 mini 0.4 nozzle template machine_start_gcode",
            "Bambu Lab A1 mini 0.4 nozzle template machine_end_gcode",
        ],
    })
    # the 0.2 nozzle variant inherits the 0.4 one, including its "include"
    write_json(root, m + "Bambu Lab A1 mini 0.2 nozzle.json", {
        "type": "machine", "name": A1_MINI_02, "inherits": A1_MINI,
        "instantiation": "true", "nozzle_diameter": ["0.2"],
    })

    f = "BBL/filament/"
    write_json(root, f + "fdm_filament_pla.json", {
        "type": "filament", "name": "fdm_filament_pla", "instantiation": "false",
        "filament_type": ["PLA"], "nozzle_temperature": ["220"],
        "nozzle_temperature_range_high": ["240"], "filament_flush_temp": ["0"],
        "textured_plate_temp": ["65"], "cool_plate_temp": ["35"], "fan_max_speed": ["100"],
        "filament_flow_ratio": ["0.98"], "filament_diameter": ["1.75"],
        "filament_retraction_length": ["nil"],
    })
    write_json(root, f + "Bambu PLA Basic @base.json", {
        "type": "filament", "name": "Bambu PLA Basic @base", "inherits": "fdm_filament_pla",
        "instantiation": "false", "filament_max_volumetric_speed": ["21"],
    })
    write_json(root, f + "Bambu PLA Basic @BBL A1M.json", {
        "type": "filament", "name": "Bambu PLA Basic @BBL A1M", "inherits": "Bambu PLA Basic @base",
        "instantiation": "true", "fan_max_speed": ["80"],
        "compatible_printers": [A1_MINI, A1_MINI_02],
    })
    write_json(root, f + "fdm_filament_pet.json", {
        "type": "filament", "name": "fdm_filament_pet", "instantiation": "false",
        "filament_type": ["PETG"], "nozzle_temperature": ["255"],
        "nozzle_temperature_range_high": ["270"], "filament_flush_temp": ["0"],
        "textured_plate_temp": ["70"], "cool_plate_temp": ["0"], "fan_max_speed": ["50"],
        "filament_flow_ratio": ["0.95"], "filament_max_volumetric_speed": ["13"],
        "filament_retraction_length": ["0.4"],
    })
    write_json(root, f + "Bambu PETG Basic @base.json", {
        "type": "filament", "name": "Bambu PETG Basic @base", "inherits": "fdm_filament_pet",
        "instantiation": "false",
    })
    write_json(root, f + "Bambu PETG Basic @BBL A1M 0.4 nozzle.json", {
        "type": "filament", "name": "Bambu PETG Basic @BBL A1M 0.4 nozzle",
        "inherits": "Bambu PETG Basic @base", "instantiation": "true",
        "compatible_printers": [A1_MINI],
    })
    # printer-independent presets (empty compatible_printers)
    lib = "OrcaFilamentLibrary/filament/"
    write_json(root, lib + "fdm_filament_common.json", {
        "type": "filament", "name": "fdm_filament_common", "instantiation": "false",
        "filament_type": ["PLA"], "nozzle_temperature": ["215"], "cool_plate_temp": ["55"],
        "textured_plate_temp": ["55"],
    })
    for name, temp in (("Generic PLA @System", "215"), ("Bambu PETG Basic @System", "240")):
        write_json(root, lib + name + ".json", {
            "type": "filament", "name": name, "inherits": "fdm_filament_common",
            "instantiation": "true", "nozzle_temperature": [temp], "compatible_printers": [],
        })
    write_json(root, "BBL/process/0.20mm Standard @BBL A1M.json", {
        "type": "process", "name": "0.20mm Standard @BBL A1M", "instantiation": "true",
        "layer_height": "0.2", "outer_wall_speed": ["200"], "outer_wall_line_width": "0.42",
        "travel_speed": ["700"],
    })


def cylinder(layers=10, radius=10):
    out = []
    for h in range(layers):
        a = np.linspace(0, 2 * np.pi, 20)
        out.append(gc.Path(radius * np.cos(a), radius * np.sin(a), np.full_like(a, (h + 1) * 0.2)))
    return out


def start_part(gcode_text):
    return gcode_text.split(";===== end of start gcode =====")[0]


def end_part(gcode_text):
    return gcode_text.split(";===== end gcode:")[1]


class DefaultBedTypeTest(unittest.TestCase):
    """The bed type without one chosen: OrcaSlicer's Preset::get_default_bed_type."""

    def test_default_bed_type(self):
        self.assertEqual(orca.default_bed_type({"default_bed_type": "Textured PEI Plate"}), "Textured PEI Plate")
        self.assertEqual(orca.default_bed_type({"default_bed_type": "1"}), "Cool Plate")     # a number
        # no bed type in the profile (Prusa, Voron, ...): a High Temp Plate, not a Cool Plate
        self.assertEqual(orca.default_bed_type({}), "High Temp Plate")
        self.assertEqual(orca.default_bed_type({"model_id": "C11"}), "High Temp Plate")     # P1P
        for model_id in ("BL-P001", "BL-P002", "C13"):                                       # the X1 family
            self.assertEqual(orca.default_bed_type({"model_id": model_id}), "Cool Plate")


class MacroTest(unittest.TestCase):
    def r(self, text, **ctx):
        return macro.render(text, ctx)

    def test_placeholders(self):
        self.assertEqual(self.r("M104 S[t]", t=[210, 220]), "M104 S210")
        self.assertEqual(self.r("[t_1]", t=[210, 220]), "220")
        self.assertEqual(self.r("{t[1] + 5}", t=[210, 220]), "225")
        self.assertEqual(self.r("S[t[i]]", t=[210, 220], i=1), "S220")   # Anycubic/Geeetech style
        self.assertEqual(self.r("S[t[0]]", t=[210, 220]), "S210")
        self.assertEqual(self.r("{5 * 0.2}"), "1")
        self.assertEqual(self.r("{7 / 2}"), "3")          # integer division like Orca
        self.assertEqual(self.r("{7.0 / 2}"), "3.5")

    def test_conditionals(self):
        tpl = '{if x > 2}big{elsif x > 1}mid{else}small{endif}'
        self.assertEqual(self.r(tpl, x=3), "big")
        self.assertEqual(self.r(tpl, x=2), "mid")
        self.assertEqual(self.r(tpl, x=0), "small")
        self.assertEqual(self.r('{if s == "PLA" and not f}y{endif}', s="PLA", f=False), "y")

    def test_statements_vectors_regex(self):
        self.assertEqual(self.r("{local a = 2; a * 3}"), "6")
        self.assertEqual(self.r("{v[1] = 9}{v[1]}", v=[1, 2]), "9")
        self.assertEqual(self.r("{local t = (4, 5, 6); t[2]}"), "6")
        self.assertEqual(self.r("{if n =~ /.*HF.*/}hf{endif}", n="Nozzle HF"), "hf")
        self.assertEqual(self.r("{max(1, min(5, 3))}"), "3")

    def test_errors(self):
        with self.assertRaises(macro.MissingVariable):
            self.r("[nope]")
        with self.assertRaises(macro.ParseError):
            self.r("{if 1}x")
        with self.assertRaises(macro.Unsupported):
            self.r("{if a then b endif}", a=1, b=2)


class MachineTestBase(unittest.TestCase):
    """A temporary profile tree and config directory, and a work directory as cwd."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        profiles = os.path.join(root, "profiles")
        make_profile_tree(profiles)
        self.config = os.path.join(root, "config")
        self.work = os.path.join(root, "work")
        os.makedirs(self.work)

        self.env = {k: os.environ.get(k) for k in ("GCOORDINATOR_ORCA_PROFILES", "GCOORDINATOR_CONFIG_DIR")}
        os.environ["GCOORDINATOR_ORCA_PROFILES"] = profiles
        os.environ["GCOORDINATOR_CONFIG_DIR"] = self.config

        index, problems = orca.build_index(profiles, "vTEST")
        self.assertEqual(problems, [])
        self.saved_index = orca._index_cache
        orca._index_cache = index
        orca._compat_cache.clear()
        profile._machine_cache.clear()

        self.cwd = os.getcwd()
        os.chdir(self.work)

    def tearDown(self):
        os.chdir(self.cwd)
        orca._index_cache = self.saved_index
        orca._compat_cache.clear()
        profile._machine_cache.clear()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def save(self, gcode):
        gcode.save("out.gcode")
        with open("out.gcode", encoding="utf-8") as f:
            return f.read()

    def write_settings(self, **values):
        with open("settings.json", "w") as f:
            json.dump(values, f)
        return "settings.json"

    def write_machine_json(self, name, data):
        d = gc.machines.override_dir(name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "machine.json"), "w") as f:
            json.dump(data, f)
        return d

    def make_custom_machine(self, name, machine_json=True):
        d = gc.machines.override_dir(name)
        os.makedirs(d)
        for which in ("start", "end"):
            with open(os.path.join(d, f"{which}_gcode.txt"), "w") as f:
                f.write(f"; {which} [printer_preset] bed [bed_temperature_initial_layer_single]\n")
        if machine_json:
            self.write_machine_json(name, {"bed_size": [220, 200], "printable_height": 250,
                                           "nozzle_diameter": 0.6})


class A1MiniProfileTest(MachineTestBase):
    def test_index_and_listing(self):
        self.assertEqual(gc.list_machines(), [A1_MINI_02, A1_MINI])
        self.assertEqual(gc.list_machines(search="a1 mini 0.4"), [A1_MINI])
        self.assertEqual(gc.list_machines(vendor="bbl"), [A1_MINI_02, A1_MINI])
        self.assertEqual(gc.list_vendors(), ["BBL"])

    def test_included_templates_are_used(self):
        out = self.save(gc.GCode(cylinder(), machine=A1_MINI))
        self.assertIn(";===== machine: A1 mini", out)
        self.assertNotIn("generic start", out)
        self.assertNotIn("generic end", out)

    def test_start_gcode(self):
        start = start_part(self.save(gc.GCode(cylinder(), machine=A1_MINI)))
        self.assertIn(f";===== start gcode: {A1_MINI} (OrcaSlicer vTEST) =====", start)
        # temperatures of the default filament (PLA) on the default bed (Textured PEI)
        self.assertIn("M140 S65", start)
        self.assertIn("M190 S65;set bed temp", start)
        self.assertIn("    M109 S220\n", start)
        self.assertIn("M1002 set_filament_type:PLA", start)
        # PLA on a 0.4 nozzle: flush at 220, speed from the filament's max volumetric speed (21)
        self.assertIn("M620.1 E F523.84318 T220", start)
        self.assertIn("G1 E50 F523.84318", start)
        self.assertIn("G29.1 Z-0.02 ; for Textured PEI Plate", start)
        # first layer box in machine coordinates: bed center (90, 90) + 20-gon of radius 10,
        # widened by the skirt distance (2 mm) as OrcaSlicer does even without a skirt
        self.assertIn("G29 A1 X78.136 Y78.034 I23.864 J23.932", start)
        # outer wall: 200 mm/s * 0.2 mm * (0.42 - 0.2 * (1 - pi/4)) = 15.08 mm3/s
        self.assertIn("G1 E10 F377.079633", start)

    def test_body_and_end_gcode(self):
        out = self.save(gc.GCode(cylinder(), machine=A1_MINI))
        body = out.split(";===== end of start gcode =====")[1].split(";===== end gcode:")[0]
        # the start G-code heats, so set_initial_settings() does not heat again
        self.assertNotIn("M109", body)
        self.assertNotIn("M190", body)
        self.assertIn("M106 S204", body)                    # fan 80 % of the A1 mini PLA preset
        # origin = bed center; travel 700 mm/s and outer wall 200 mm/s of the process preset
        self.assertIn("G0 F42000 X100.000 Y90.000 Z0.200", body)
        self.assertIn("G1 F12000 X", body)
        end = end_part(out)
        self.assertIn("G1 Z2.5 F900", end)    # max_layer_z (2.0) + 0.5
        self.assertIn("G1 Z102 F600", end)    # max_layer_z + 100 < 180

    def test_02_nozzle_inherits_templates(self):
        start = start_part(self.save(gc.GCode(cylinder(), machine=A1_MINI_02)))
        self.assertIn(";===== machine: A1 mini", start)
        # nozzle_diameter == 0.2 takes the other branch: flush at the filament's flush temperature
        self.assertIn("M620.1 E F523.84318 T240", start)

    def test_filament(self):
        g = gc.GCode(cylinder(), machine=A1_MINI, filament="Bambu PETG Basic")
        # the preset made for the printer wins over the printer-independent one
        self.assertEqual(g.resolved.filament_name, "Bambu PETG Basic @BBL A1M 0.4 nozzle")
        start = start_part(self.save(g))
        self.assertIn("M1002 set_filament_type:PETG", start)
        self.assertIn("M190 S70;set bed temp", start)
        self.assertIn("    M109 S255\n", start)
        self.assertIn("T270", start)          # not PLA: flush at nozzle_temperature_range_high
        self.assertIn("M620.1 E F324.28387", start)   # max volumetric speed 13

    def test_printer_independent_filament(self):
        self.assertIn("Generic PLA", gc.list_filaments(A1_MINI))
        # no PETG preset is made for the 0.2 nozzle: the printer-independent one is used
        self.assertIn("Bambu PETG Basic", gc.list_filaments(A1_MINI_02))
        g = gc.GCode(cylinder(), machine=A1_MINI_02, filament="Bambu PETG Basic")
        self.assertEqual(g.resolved.filament_name, "Bambu PETG Basic @System")
        self.assertEqual(g.resolved.values["nozzle_temperature"], 240)

    def test_unknown_filament(self):
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.GCode(cylinder(), machine=A1_MINI, filament="Bambu PETG Basc")
        self.assertIn("'Bambu PETG Basic'", str(cm.exception))
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.GCode(cylinder(), machine=A1_MINI, filament="Bambu PETG Basic @BBL A1M 0.4 nozzle")
        self.assertIn("without the '@...' part", str(cm.exception))
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.GCode(cylinder(), machine=A1_MINI, filament="PETG")
        self.assertIn("'Bambu PETG Basic'", str(cm.exception))

    def test_bed_type(self):
        start = start_part(self.save(gc.GCode(cylinder(), machine=A1_MINI, bed_type="Cool Plate")))
        self.assertIn("M190 S35;set bed temp", start)            # cool_plate_temp of the PLA preset
        self.assertNotIn("G29.1", start)                         # no textured plate offset
        with self.assertRaises(gc.SettingsError):
            gc.GCode(cylinder(), machine=A1_MINI, bed_type="Glass")

    def test_explicit_start_gcode_wins(self):
        g = gc.GCode(cylinder(), machine=A1_MINI, start_gcode="; my start\n")
        out = self.save(g)
        self.assertTrue(out.startswith("; my start\n"))
        self.assertIn("M109 S220", out)              # gcoordinator heats again
        self.assertIn(f";===== end gcode: {A1_MINI}", out)  # end G-code still from the machine

    def test_explicit_start_gcode_avoids_unrenderable_template(self):
        # a start template that cannot be rendered is not needed when text replaces it
        d = gc.machines.override_dir(A1_MINI)
        os.makedirs(d)
        with open(os.path.join(d, "start_gcode.txt"), "w") as f:
            f.write("M190 S[no_such_variable]\n")
        with self.assertRaises(gc.MachineProfileError):
            self.save(gc.GCode(cylinder(), machine=A1_MINI))
        g = gc.GCode(cylinder(), machine=A1_MINI, start_gcode="; my start\n")
        self.assertTrue(self.save(g).startswith("; my start\n"))
        with self.assertRaisesRegex(TypeError, "G-code text"):
            gc.GCode(cylinder(), machine=A1_MINI, start_gcode=123)

    def test_settings_file(self):
        path = self.write_settings(machine=A1_MINI, bed_temperature=75, origin=[50, 60])
        out = self.save(gc.GCode(cylinder(), path))
        self.assertIn(f"start gcode: {A1_MINI}", out)
        self.assertIn("M190 S75;set bed temp", out)       # bed temperature from the settings
        self.assertIn("G0 F42000 X60.000 Y60.000 Z0.200", out)  # origin from the settings

    def test_argument_overrides_settings(self):
        path = self.write_settings(machine=A1_MINI_02)
        self.assertEqual(gc.GCode(cylinder(), path, machine=A1_MINI).machine.name, A1_MINI)

    def test_local_override(self):
        d = gc.machines.override_dir(A1_MINI)
        os.makedirs(d)
        with open(os.path.join(d, "start_gcode.txt"), "w") as f:
            f.write("; my A1 mini start, nozzle {nozzle_temperature[0]}\nG28\n")
        out = self.save(gc.GCode(cylinder(), machine=A1_MINI))
        self.assertIn("; my A1 mini start, nozzle 220", out)
        self.assertIn("(local file", out)
        self.assertIn("M109 S220", out)   # the override does not heat -> gcoordinator heats
        self.assertIn("(OrcaSlicer vTEST)", end_part(out))

    def test_settings_without_origin(self):
        out = self.save(gc.GCode(cylinder(), self.write_settings(machine=A1_MINI)))
        self.assertIn("G0 F42000 X100.000 Y90.000 Z0.200", out)   # bed center

    def test_printable_area_as_one_string(self):
        # some Creality profiles write the printable area as one string
        self.assertEqual(orca.parse_points("0x0,300x0,300x300,0x300"),
                         [(0, 0), (300, 0), (300, 300), (0, 300)])

    def test_nozzle_diameter_from_machine(self):
        self.assertEqual(gc.GCode(cylinder(), machine=A1_MINI).resolved.values["nozzle_diameter"], 0.4)
        self.assertEqual(gc.GCode(cylinder(), machine=A1_MINI_02).resolved.values["nozzle_diameter"], 0.2)

    def test_custom_machine(self):
        self.make_custom_machine("My Own Printer")
        self.assertIn("My Own Printer", gc.list_machines())
        g = gc.GCode(cylinder(), machine="My Own Printer")
        self.assertEqual(g.resolved.values["nozzle_diameter"], 0.6)
        self.assertIsNone(g.resolved.filament_name)
        out = self.save(g)
        self.assertIn("; start My Own Printer bed 60", out)   # gcoordinator defaults
        self.assertIn("G0 F9000 X120.000 Y100.000 Z0.200", out)    # center of the 220 x 200 bed
        self.assertIn("M109 S210", out)                       # the start G-code does not heat
        # only printer-independent filaments fit a custom machine
        self.assertEqual(gc.list_filaments("My Own Printer"), ["Bambu PETG Basic", "Generic PLA"])
        g = gc.GCode(cylinder(), machine="My Own Printer", filament="Generic PLA")
        self.assertEqual(g.resolved.values["nozzle_temperature"], 215)

    def test_custom_machine_needs_machine_json(self):
        self.make_custom_machine("My Own Printer", machine_json=False)
        self.assertNotIn("My Own Printer", gc.list_machines())
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.GCode(cylinder(), machine="My Own Printer")
        self.assertIn("machine.json", str(cm.exception))

    def test_derived_machine(self):
        self.write_machine_json("A1 mini 1.2", {"inherits": A1_MINI, "nozzle_diameter": 1.2})
        self.assertIn("A1 mini 1.2", gc.list_machines())
        g = gc.GCode(cylinder(), machine="A1 mini 1.2")
        self.assertEqual(g.resolved.values["nozzle_diameter"], 1.2)
        out = self.save(g)
        start = start_part(out)
        self.assertIn(f";===== start gcode: A1 mini 1.2 (inherited from '{A1_MINI}': OrcaSlicer vTEST)", start)
        self.assertIn(";===== machine: A1 mini", start)
        self.assertIn("M620.1 E F523.84318 T220", start)   # filament preset of the base machine
        self.assertIn("G0 F42000 X100.000 Y90.000 Z0.200", out)  # bed of the base machine
        self.assertIn("(inherited from", end_part(out))
        # the filaments of the base machine fit
        g = gc.GCode(cylinder(), machine="A1 mini 1.2", filament="Bambu PETG Basic")
        self.assertEqual(g.resolved.filament_name, "Bambu PETG Basic @BBL A1M 0.4 nozzle")

    def test_derived_machine_nozzle_reaches_templates(self):
        # the A1 mini template branches on nozzle_diameter == 0.2
        self.write_machine_json("A1 mini 0.2 mod", {"inherits": A1_MINI, "nozzle_diameter": 0.2})
        start = start_part(self.save(gc.GCode(cylinder(), machine="A1 mini 0.2 mod")))
        self.assertIn("M620.1 E F523.84318 T240", start)

    def test_derived_machine_overrides(self):
        d = self.write_machine_json("Big A1 mini", {"inherits": A1_MINI, "bed_size": [250, 200],
                                                    "printable_height": 300})
        with open(os.path.join(d, "end_gcode.txt"), "w") as f:
            f.write("; my end at Z{max_layer_z + 10}\n")
        m = gc.machines.get_machine("Big A1 mini")
        self.assertEqual((m.bed_max, m.printable_height, m.nozzle_diameter), ([250, 200], 300, 0.4))
        out = self.save(gc.GCode(cylinder(), machine="Big A1 mini"))
        self.assertIn("G0 F42000 X135.000 Y100.000 Z0.200", out)
        self.assertIn("; my end at Z12", out)
        self.assertIn(";===== machine: A1 mini", start_part(out))
        # a derived machine can be the base of another one
        self.write_machine_json("Big A1 mini 0.6", {"inherits": "Big A1 mini", "nozzle_diameter": 0.6})
        m = gc.machines.get_machine("Big A1 mini 0.6")
        self.assertEqual((m.bed_max, m.nozzle_diameter), ([250, 200], 0.6))

    def test_derived_machine_errors(self):
        self.write_machine_json("Loop A", {"inherits": "Loop B"})
        self.write_machine_json("Loop B", {"inherits": "Loop A"})
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.machines.get_machine("Loop A")
        self.assertIn("inherits loop", str(cm.exception))
        self.write_machine_json("Typo", {"inherits": "Bambu Lab A1 mini 0.4 nozle"})
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.machines.get_machine("Typo")
        self.assertIn("Did you mean", str(cm.exception))
        self.write_machine_json("Bad key", {"inherits": A1_MINI, "nozzle": 1.2})
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.machines.get_machine("Bad key")
        self.assertIn("unknown keys", str(cm.exception))

    def test_unknown_machine(self):
        with self.assertRaises(gc.MachineProfileError) as cm:
            gc.GCode(cylinder(), machine="Bambu Lab A1 mini 0.4 nozle")
        self.assertIn("Did you mean", str(cm.exception))
        self.assertIn(A1_MINI, str(cm.exception))

    def test_machine_is_required(self):
        with self.assertRaises(gc.SettingsError) as cm:
            gc.GCode(cylinder())
        self.assertIn("no printer specified", str(cm.exception))
        with self.assertRaises(gc.SettingsError):
            gc.GCode(cylinder(), self.write_settings(nozzle_temperature=200))

    def test_show_machine_gcode(self):
        text = gc.show_machine_gcode(A1_MINI, {"filament": "Bambu PETG Basic"})
        self.assertIn(";===== machine: A1 mini", text)
        self.assertIn("set_filament_type:PETG", text)


@unittest.skipUnless(os.environ.get("GCOORDINATOR_TEST_ORCA_PROFILES"),
                     "set GCOORDINATOR_TEST_ORCA_PROFILES to OrcaSlicer's resources/profiles")
class RealA1MiniProfileTest(unittest.TestCase):
    """The bundled index + the real OrcaSlicer A1 mini profiles."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in ("GCOORDINATOR_ORCA_PROFILES", "GCOORDINATOR_CONFIG_DIR")}
        os.environ["GCOORDINATOR_ORCA_PROFILES"] = os.environ["GCOORDINATOR_TEST_ORCA_PROFILES"]
        os.environ["GCOORDINATOR_CONFIG_DIR"] = os.path.join(self.tmp.name, "config")
        profile._machine_cache.clear()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.cwd)
        profile._machine_cache.clear()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def save(self, g):
        g.save("out.gcode")
        with open("out.gcode", encoding="utf-8") as f:
            return f.read()

    def test_a1_mini(self):
        out = self.save(gc.GCode(cylinder(), machine=A1_MINI))
        start = start_part(out)
        self.assertIn(";===== machine: A1 mini", start)
        self.assertIn("M1002 gcode_claim_action", start)
        self.assertIn("M190 S65", start)     # Bambu PLA Basic on the Textured PEI Plate
        self.assertIn("M109 S220", start)
        self.assertIn("M620 S0A", start)
        self.assertNotIn("M109", out.split(";===== end of start gcode =====")[1].split(";===== end gcode:")[0])
        self.assertIn("M104 S0", end_part(out))

    def test_a1_mini_petg(self):
        g = gc.GCode(cylinder(), machine=A1_MINI, filament="Bambu PETG Basic", bed_type="Cool Plate")
        self.assertEqual(g.resolved.filament_name, "Bambu PETG Basic @BBL A1M 0.4 nozzle")
        start = start_part(self.save(g))
        self.assertIn("set_filament_type:PETG", start)
        self.assertNotIn("G29.1 Z-0.02", start)


if __name__ == "__main__":
    unittest.main()
