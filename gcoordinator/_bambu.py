"""
Bambu Lab print files (.gcode.3mf): GCode.save("object.gcode.3mf").

A .gcode.3mf is a zip archive, the "sliced plate" file Bambu Studio exports:
the G-code (Metadata/plate_1.gcode) with its MD5, the printer / filament
settings, print information (time, filament use), and preview images. Bambu
Connect and the printers read it; Bambu Studio opens it as a sliced file.

The G-code gets what the printer's screen uses: a header block (layer count,
filament use, time), the settings as comments, and at each layer M73 L / M991
(layer number) and M73 P / R (progress, minutes left).
"""

import datetime
import hashlib
import json
import math
import re
import struct
import zipfile
import zlib

import numpy as np



def _version() -> str:
    try:
        from importlib.metadata import version
        return version("gcoordinator")
    except Exception:
        return ""

# The Bambu Studio release this file presents itself as (a real release:
# Bambu's tools read the version from the files).
STUDIO_VERSION = "02.04.00.70"

# plate_1.json names of the bed types
_BED_TYPE_IDS = {
    "Cool Plate": "cool_plate",
    "Engineering Plate": "eng_plate",
    "High Temp Plate": "hot_plate",
    "Textured PEI Plate": "textured_plate",
    "Textured Cool Plate": "textured_cool_plate",
    "Supertack Plate": "supertack_plate",
}

# Bambu's filament ids of the generic filaments, by type
_GENERIC_FILAMENT_IDS = {
    "PLA": "GFL99", "PETG": "GFG99", "ABS": "GFB99", "ASA": "GFB98", "TPU": "GFU99",
    "PA": "GFN99", "PC": "GFC99", "PVA": "GFS99", "HIPS": "GFS98",
}

# Profile bookkeeping that a project's settings do not carry
_PROFILE_ONLY_KEYS = {
    "type", "name", "inherits", "instantiation", "include", "setting_id", "description",
    "compatible_printers", "compatible_printers_condition", "compatible_prints",
    "compatible_prints_condition", "renamed_from", "base_id", "filament_id", "is_custom_defined",
}

# Settings Bambu Studio writes into every project (its default values) that the
# OrcaSlicer profiles leave out. Bambu Connect does not take a file without them.
# They do not change the G-code, which gcoordinator writes.
_STUDIO_DEFAULTS = {
    'accel_to_decel_enable': "0",
    'accel_to_decel_factor': "50%",
    'apply_scarf_seam_on_circles': "1",
    'apply_top_surface_compensation': "0",
    'auto_disable_filter_on_overheat': "0",
    'bed_custom_model': "",
    'bed_custom_texture': "",
    'bed_temperature_formula': "by_first_filament",
    'before_layer_change_gcode': "",
    'bridge_angle': "0",
    'brim_type': "auto_brim",
    'default_jerk': "0",
    'detect_narrow_internal_solid_infill': "1",
    'embedding_wall_into_infill': "0",
    'enable_overhang_bridge_fan': ["1"],
    'enable_pressure_advance': ["0"],
    'enforce_support_layers': "0",
    'ensure_vertical_shell_thickness': "enabled",
    'exclude_object': "1",
    'extruder_ams_count': ["1#0|4#0", "1#0|4#0"],
    'extruder_nozzle_stats': ["Standard#1"],
    'filament_change_length_nc': ["10"],
    'filament_colour_type': ["1"],
    'filament_map_mode': "Auto For Flush",
    'filament_notes': "",
    'filament_nozzle_map': ["0", "0"],
    'filament_self_index': ["1"],
    'filament_volume_map': ["0", "0"],
    'filter_out_gap_fill': "0",
    'first_layer_print_sequence': ["0"],
    'first_x_layer_fan_speed': ["0"],
    'flush_into_infill': "0",
    'flush_into_objects': "0",
    'flush_into_support': "1",
    'flush_multiplier': ["1"],
    'flush_volumes_matrix': ["0"],
    'flush_volumes_vector': ["140", "140"],
    'gcode_add_line_number': "0",
    'has_scarf_joint_seam': "0",
    'independent_support_layer_height': "1",
    'infill_jerk': "9",
    'initial_layer_flow_ratio': "1",
    'initial_layer_jerk': "9",
    'inner_wall_jerk': "9",
    'interlocking_beam': "0",
    'interlocking_beam_layer_count': "2",
    'interlocking_beam_width': "0.8",
    'interlocking_boundary_avoidance': "2",
    'interlocking_depth': "2",
    'interlocking_orientation': "22.5",
    'internal_bridge_support_thickness': "0.8",
    'internal_solid_infill_pattern': "zig-zag",
    'ironing_direction': "45",
    'ironing_pattern': "zig-zag",
    'is_infill_first': "0",
    'min_bead_width': "85%",
    'min_feature_size': "25%",
    'mmu_segmented_region_interlocking_depth': "0",
    'mmu_segmented_region_max_width': "0",
    'nozzle_type': ["stainless_steel"],
    'nozzle_volume_type': ["Standard"],
    'only_one_wall_first_layer': "0",
    'ooze_prevention': "0",
    'other_layers_print_sequence': ["0"],
    'other_layers_print_sequence_nums': "0",
    'outer_wall_jerk': "9",
    'overhang_threshold_participating_cooling': ["95%"],
    'overhang_totally_speed': ["10"],
    'post_process': [],
    'precise_outer_wall': "0",
    'precise_z_height': "0",
    'pressure_advance': ["0.02"],
    'prime_tower_extra_rib_length': "0",
    'prime_tower_fillet_wall': "1",
    'prime_tower_infill_gap': "150%",
    'prime_tower_rib_wall': "1",
    'prime_tower_rib_width': "8",
    'prime_tower_skip_points': "1",
    'prime_volume_mode': "Default",
    'print_flow_ratio': "1",
    'printer_notes': "",
    'printhost_authorization_type': "key",
    'printhost_ssl_ignore_revoke': "0",
    'printing_by_object_gcode': "",
    'process_notes': "",
    'raft_contact_distance': "0.1",
    'raft_expansion': "1.5",
    'raft_first_layer_density': "90%",
    'raft_first_layer_expansion': "-1",
    'role_base_wipe_speed': "1",
    'seam_gap': "15%",
    'seam_slope_conditional': "1",
    'seam_slope_entire_loop': "0",
    'seam_slope_inner_walls': "1",
    'seam_slope_steps': "10",
    'silent_mode': "0",
    'slice_closing_radius': "0.049",
    'slicing_mode': "regular",
    'smooth_coefficient': "80",
    'smooth_speed_discontinuity_area': "1",
    'sparse_infill_anchor': "400%",
    'sparse_infill_anchor_max': "20",
    'spiral_mode_max_xy_smoothing': "200%",
    'spiral_mode_smooth': "0",
    'start_end_points': ["30x-3", "54x245"],
    'support_angle': "0",
    'support_bottom_interface_spacing': "0.5",
    'support_critical_regions_only': "0",
    'support_interface_not_for_body': "1",
    'support_object_first_layer_gap': "0.2",
    'support_remove_small_overhang': "1",
    'template_custom_gcode': "",
    'thick_bridges': "0",
    'thumbnail_size': ["50x50"],
    'timelapse_type': "0",
    'top_area_threshold': "200%",
    'top_one_wall_type': "all top",
    'top_surface_jerk': "9",
    'top_z_overrides_xy_distance': "0",
    'travel_jerk': "9",
    'tree_support_branch_diameter_angle': "5",
    'tree_support_branch_distance': "5",
    'use_firmware_retraction': "0",
    'use_relative_e_distances': "1",
    'wall_distribution_count': "1",
    'wall_sequence': "inner wall/outer wall",
    'wall_transition_angle': "10",
    'wall_transition_filter_deviation': "25%",
    'wall_transition_length': "100%",
    'wipe_speed': "80%",
    'wipe_tower_rotation_angle': "0",
    'wipe_tower_x': ["15"],
    'wipe_tower_y': ["140.972"],
    'wrapping_detection_layers': "20",
}

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
 <Default Extension="png" ContentType="image/png"/>
 <Default Extension="gcode" ContentType="text/x.gcode"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
 <Relationship Target="/Metadata/plate_1.png" Id="rel-2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"/>
 <Relationship Target="/Metadata/plate_1.png" Id="rel-4" Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-middle"/>
 <Relationship Target="/Metadata/plate_1_small.png" Id="rel-5" Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-small"/>
</Relationships>"""

MODEL = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">
 <metadata name="Application">BambuStudio-{version}</metadata>
 <metadata name="BambuStudio:3mfVersion">1</metadata>
 <metadata name="Copyright"></metadata>
 <metadata name="CreationDate">{date}</metadata>
 <metadata name="Description"></metadata>
 <metadata name="Designer"></metadata>
 <metadata name="DesignerCover"></metadata>
 <metadata name="DesignerUserId"></metadata>
 <metadata name="License"></metadata>
 <metadata name="ModificationDate">{date}</metadata>
 <metadata name="Origin"></metadata>
 <metadata name="ProfileCover"></metadata>
 <metadata name="ProfileDescription"></metadata>
 <metadata name="ProfileTitle"></metadata>
 <metadata name="Title"></metadata>
 <resources>
 </resources>
 <build/>
</model>
"""

MODEL_SETTINGS_RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/Metadata/plate_1.gcode" Id="rel-1" Type="http://schemas.bambulab.com/package/2021/gcode"/>
</Relationships>"""

MODEL_SETTINGS = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <plate>
    <metadata key="plater_id" value="1"/>
    <metadata key="plater_name" value=""/>
    <metadata key="locked" value="false"/>
    <metadata key="filament_map_mode" value="Auto For Flush"/>
    <metadata key="filament_maps" value="1"/>
    <metadata key="filament_volume_maps" value="0"/>
    <metadata key="gcode_file" value="Metadata/plate_1.gcode"/>
    <metadata key="thumbnail_file" value="Metadata/plate_1.png"/>
    <metadata key="thumbnail_no_light_file" value="Metadata/plate_no_light_1.png"/>
    <metadata key="top_file" value="Metadata/top_1.png"/>
    <metadata key="pick_file" value="Metadata/pick_1.png"/>
    <metadata key="pattern_bbox_file" value="Metadata/plate_1.json"/>
  </plate>
</config>
"""

CUT_INFORMATION = """<?xml version="1.0" encoding="utf-8"?>
<objects>
 <object id="1">
  <cut_id id="0" check_sum="1" connectors_cnt="0"/>
 </object>
</objects>
"""


def _xml(value) -> str:
    return (str(value).replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def model_id(machine) -> str:
    """Bambu Lab's model id of the printer (e.g. "N1"), or a ValueError."""
    mid = machine.machine.get("model_id")
    if not mid:
        raise ValueError(
            f".gcode.3mf files are for Bambu Lab printers; '{machine.name}' is not one "
            "(or a custom machine that does not inherit one). Save as .gcode instead.")
    return mid


# -- settings ------------------------------------------------------------------

def _first(value, default=None):
    if isinstance(value, list):
        return value[0] if value else default
    return default if value in (None, "") else value


def filament_info(gcode) -> dict:
    """type, Bambu filament id, color, density and preset name of the filament."""
    f = gcode.resolved.filament or {}
    ftype = str(_first(f.get("filament_type"), "PLA"))
    fid = str(f.get("filament_id") or "")
    if not re.fullmatch(r"GF[A-Z0-9]\d{2}", fid):
        m = re.match(r"GFS([A-Z0-9]\d{2})", str(f.get("setting_id") or ""))
        fid = "GF" + m.group(1) if m else _GENERIC_FILAMENT_IDS.get(ftype.upper(), "GFL99")
    color = str(_first(f.get("default_filament_colour"), "") or "#FFFFFF")
    try:
        density = float(_first(f.get("filament_density"), 1.24))
    except ValueError:
        density = 1.24
    return {"type": ftype, "id": fid, "color": color, "density": density or 1.24,
            "name": f.get("name") or ""}


def _as_config_value(value):
    if isinstance(value, list):
        return [_as_config_value(v) for v in value]
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return f"{value:.10g}"
    return str(value)


def project_settings(gcode) -> dict:
    """
    The settings of the print, as Bambu Studio stores them in a project: the
    printer's, its process' and the filament's settings, with this print's
    temperatures and layer height.
    """
    m = gcode.machine
    fil = filament_info(gcode)
    v = gcode.resolved.values
    out = {}
    for d in (m.machine, m.process, gcode.resolved.filament or {}):
        out.update({k: val for k, val in d.items() if k not in _PROFILE_ONLY_KEYS})
    bed_type = gcode.resolved.bed_type
    out.update({
        "from": "project",
        "name": "project_settings",
        "version": STUDIO_VERSION,
        "printer_settings_id": m.compat_name or m.name,
        "print_settings_id": m.process.get("name", ""),
        "filament_settings_id": [fil["name"]],
        "filament_ids": [fil["id"]],
        "filament_colour": [fil["color"]],
        "filament_type": [fil["type"]],
        "curr_bed_type": bed_type,
        "layer_height": v["layer_height"],
        "nozzle_temperature": [v["nozzle_temperature"]],
        "nozzle_temperature_initial_layer": [v["nozzle_temperature"]],
        "filament_diameter": [v["filament_diameter"]],
    })
    try:
        from gcoordinator.machines.orca import BED_TYPES
        key = BED_TYPES[bed_type]
        out[key] = [v["bed_temperature"]]
        out[key + "_initial_layer"] = [v["bed_temperature"]]
    except KeyError:
        pass
    # keys Bambu's tools expect in every project
    for key, default in (("default_filament_colour", [""]), ("host_type", "octoprint"),
                         ("filament_map", ["1"]), ("default_bed_type", ""),
                         ("print_compatible_printers", [m.compat_name or m.name]),
                         ("filament_multi_colour", [fil["color"]]), *_STUDIO_DEFAULTS.items()):
        out.setdefault(key, default)
    return {k: _as_config_value(out[k]) for k in sorted(out)}


def _config_comment(key, value) -> str:
    """'; key = value' as Bambu Studio writes settings into G-code."""
    if isinstance(value, list):
        if any(("," in x) or (";" in x) or ('"' in x) or ("\n" in x) for x in value):
            value = ",".join('"' + x.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
                             for x in value)
        else:
            value = ",".join(value)
    else:
        value = value.replace("\n", "\\n")
    return f"; {key} = {value}"


# -- G-code --------------------------------------------------------------------

def _duration(seconds) -> str:
    s = int(round(seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    parts = [f"{d}d"] if d else []
    if d or h:
        parts.append(f"{h}h")
    parts += [f"{m}m", f"{s}s"]
    return " ".join(parts)


def summary(gcode, stats) -> dict:
    """time (s), filament length (mm), volume (cm³), weight (g), max z."""
    fil = filament_info(gcode)
    length = sum(stats["extrusion"])
    area = math.pi * (gcode.resolved.values["filament_diameter"] / 2) ** 2
    volume = length * area / 1000
    return {"time": sum(stats["time"]), "length": length, "volume": volume,
            "weight": volume * fil["density"], "density": fil["density"],
            "max_z": max(float(p.z.max()) for p in gcode.paths)}


def gcode_text(gcode, settings) -> tuple:
    """(Bambu Lab G-code, stats)"""
    body, stats = gcode._render(bambu=True)
    info = summary(gcode, stats)
    header = [
        "; HEADER_BLOCK_START",
        f"; generated by gcoordinator {_version()}",
        f"; model printing time: {_duration(info['time'])}; total estimated time: {_duration(info['time'])}",
        f"; total layer number: {stats['layer_count']}",
        f"; total filament length [mm] : {info['length']:.2f}",
        f"; total filament volume [cm^3] : {info['volume']:.2f}",
        f"; total filament weight [g] : {info['weight']:.2f}",
        f"; filament_density: {info['density']:g}",
        f"; filament_diameter: {gcode.resolved.values['filament_diameter']:g}",
        f"; max_z_height: {info['max_z']:.2f}",
        "; filament: 1",
        "; HEADER_BLOCK_END",
        "",
        "; CONFIG_BLOCK_START",
        *(_config_comment(k, v) for k, v in settings.items()),
        "; CONFIG_BLOCK_END",
        "",
        "; EXECUTABLE_BLOCK_START",
        f"M73 P0 R{int(round(info['time'] / 60))}",
    ]
    text = "\n".join(header) + "\n" + body.rstrip("\n") + "\nM73 P100 R0\n; EXECUTABLE_BLOCK_END\n"
    return text, stats


# -- preview images ------------------------------------------------------------

def _png(rgba) -> bytes:
    """PNG file of an (h, w, 4) uint8 array."""
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _hex_color(color):
    c = color.lstrip("#")
    try:
        return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)
    except (ValueError, IndexError):
        return np.array([242.0, 117.0, 78.0])


def preview_png(paths, size, color="#F2754E", view="iso", line_width=0.4) -> bytes:
    """
    A size x size PNG of the printed paths (transparent background): seen from
    the front right and above ("iso") or from the top ("top"), shaded by height.
    """
    x = np.concatenate([p.x for p in paths])
    y = np.concatenate([p.y for p in paths])
    z = np.concatenate([p.z for p in paths])
    starts = np.cumsum([0] + [len(p.x) for p in paths])[:-1]
    keep = np.ones(len(x), dtype=bool)
    keep[starts] = False                      # a segment ends at every point but the first of a path
    if view == "top":
        u, v, depth = x, -y, z
    else:
        c, s = math.cos(math.radians(45)), math.sin(math.radians(45))
        u = c * x - s * y
        v = -(0.5 * (s * x + c * y) + 0.85 * z)
        depth = z * 0.85 - 0.5 * (s * x + c * y)
    # samples along each segment, about a pixel apart
    span = max(np.ptp(u), np.ptp(v), 1e-9)
    scale = (size * 0.9) / span
    seg = np.flatnonzero(keep)
    du, dv = (u[seg] - u[seg - 1]) * scale, (v[seg] - v[seg - 1]) * scale
    n = np.maximum(1, np.ceil(np.hypot(du, dv)).astype(int))
    idx = np.repeat(seg, n)
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + 1) / np.repeat(n, n)
    su = u[idx - 1] + (u[idx] - u[idx - 1]) * t
    sv = v[idx - 1] + (v[idx] - v[idx - 1]) * t
    sd = depth[idx - 1] + (depth[idx] - depth[idx - 1]) * t
    sz = z[idx - 1] + (z[idx] - z[idx - 1]) * t
    px = ((su - (u.min() + u.max()) / 2) * scale + size / 2).astype(int).clip(0, size - 1)
    py = ((sv - (v.min() + v.max()) / 2) * scale + size / 2).astype(int).clip(0, size - 1)
    order = np.argsort(sd, kind="stable")
    zr = (sz - z.min()) / max(np.ptp(z), 1e-9)
    shade = (0.55 + 0.45 * zr)[:, None] * _hex_color(color)[None, :]
    img = np.zeros((size, size, 4), dtype=np.uint8)
    py, px, rgb = py[order], px[order], shade[order].clip(0, 255).astype(np.uint8)
    brush = range(max(1, int(round(line_width * scale))))     # lines as wide as the nozzle
    for dy in brush:
        for dx in brush:
            yy, xx = (py + dy).clip(0, size - 1), (px + dx).clip(0, size - 1)
            img[yy, xx, :3] = rgb
            img[yy, xx, 3] = 255
    return _png(img)


# -- the archive ---------------------------------------------------------------

def slice_info(gcode, info, fil) -> str:
    nd = gcode.resolved.values["nozzle_diameter"]
    used_m = info["length"] / 1000
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<config>
  <header>
    <header_item key="X-BBL-Client-Type" value="slicer"/>
    <header_item key="X-BBL-Client-Version" value="{STUDIO_VERSION}"/>
  </header>
  <plate>
    <metadata key="index" value="1"/>
    <metadata key="extruder_type" value="0"/>
    <metadata key="nozzle_volume_type" value="0"/>
    <metadata key="printer_model_id" value="{_xml(model_id(gcode.machine))}"/>
    <metadata key="nozzle_diameters" value="{nd:g}"/>
    <metadata key="timelapse_type" value="0"/>
    <metadata key="prediction" value="{int(round(info['time']))}"/>
    <metadata key="weight" value="{info['weight']:.2f}"/>
    <metadata key="outside" value="false"/>
    <metadata key="support_used" value="false"/>
    <metadata key="label_object_enabled" value="false"/>
    <metadata key="filament_maps" value="1"/>
    <metadata key="limit_filament_maps" value="0"/>
    <object identify_id="1" name="gcoordinator" skipped="false" />
    <filament id="1" tray_info_idx="{_xml(fil['id'])}" type="{_xml(fil['type'])}" color="{_xml(fil['color'])}" used_m="{used_m:.2f}" used_g="{info['weight']:.2f}" group_id="0" nozzle_diameter="{nd:.2f}" volume_type="Standard"/>
    <layer_filament_lists>
      <layer_filament_list filament_list="0" layer_ranges="0 {max(0, info['layers'] - 1)}" />
    </layer_filament_lists>
  </plate>
</config>
"""


def plate_json(gcode, fil) -> str:
    v = gcode.resolved.values
    x = np.concatenate([p.x for p in gcode.paths]) + v["x_origin"]
    y = np.concatenate([p.y for p in gcode.paths]) + v["y_origin"]
    bbox = [round(float(x.min()), 3), round(float(y.min()), 3),
            round(float(x.max()), 3), round(float(y.max()), 3)]
    data = {
        "bbox_all": bbox,
        "bbox_objects": [{"area": round((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]), 3), "bbox": bbox,
                          "id": 1, "layer_height": v["layer_height"], "name": "gcoordinator"}],
        "bed_type": _BED_TYPE_IDS.get(gcode.resolved.bed_type, "textured_plate"),
        "filament_colors": [fil["color"]],
        "filament_ids": [0],
        "first_extruder": 0,
        "is_seq_print": False,
        "nozzle_diameter": v["nozzle_diameter"],
        "version": 2,
    }
    return json.dumps(data, separators=(",", ":"))


def write_gcode_3mf(gcode, file_path) -> None:
    """Write gcode as a Bambu Lab .gcode.3mf file."""
    model_id(gcode.machine)                     # fail early for other printers
    settings = project_settings(gcode)
    text, stats = gcode_text(gcode, settings)
    data = text.encode("utf-8")
    info = dict(summary(gcode, stats), layers=stats["layer_count"])
    fil = filament_info(gcode)
    color = fil["color"] if fil["color"].upper() not in ("#FFFFFF", "") else "#F2754E"
    nd = gcode.resolved.values["nozzle_diameter"]
    big = preview_png(gcode.paths, 512, color, line_width=nd)
    top = preview_png(gcode.paths, 512, color, view="top", line_width=nd)
    files = [
        ("[Content_Types].xml", CONTENT_TYPES),
        ("Metadata/plate_1.png", big),
        ("Metadata/plate_1_small.png", preview_png(gcode.paths, 128, color, line_width=nd)),
        ("Metadata/plate_no_light_1.png", big),
        ("Metadata/top_1.png", top),
        ("Metadata/pick_1.png", top),
        ("Metadata/plate_1.json", plate_json(gcode, fil)),
        ("3D/3dmodel.model", MODEL.format(version=STUDIO_VERSION,
                                          date=datetime.date.today().isoformat())),
        ("Metadata/project_settings.config", json.dumps(settings, indent=4) + "\n"),
        ("Metadata/plate_1.gcode.md5", hashlib.md5(data).hexdigest().upper()),
        ("Metadata/plate_1.gcode", data),
        ("Metadata/_rels/model_settings.config.rels", MODEL_SETTINGS_RELS),
        ("Metadata/model_settings.config", MODEL_SETTINGS),
        ("Metadata/cut_information.xml", CUT_INFORMATION),
        ("Metadata/slice_info.config", slice_info(gcode, info, fil)),
        ("Metadata/filament_sequence.json", '{"plate_1":{"sequence":[1]}}'),
        ("_rels/.rels", RELS),
    ]
    with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files:
            z.writestr(name, content)
