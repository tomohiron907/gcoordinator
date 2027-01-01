"""
Renders printed lines with Blender (Cycles), for gc.render().

This is the only file that uses Blender. gcoordinator never imports it: _render.py runs it as a
script, in a separate process, with a Python that has the "bpy" package (Blender as a Python
module, GPL-3.0-or-later). bpy is not part of gcoordinator and does not come with it; the person
who wants renders installs it (python -m gcoordinator render --setup). This file must therefore
not import gcoordinator either: that Python need not have it.

    python _blender.py lines.npz job.json
"""

import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

SIDES = 8           # of a line's cross-section


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def split_turns(c, lengths, *values):
    """The same lines, cut in two where they turn back sharply: a tube cannot bend there."""
    line = np.repeat(np.arange(len(lengths)), lengths)
    d = unit(np.diff(c, axis=0))
    inside = (line[1:-1] == line[:-2]) & (line[1:-1] == line[2:])
    turns = np.flatnonzero(inside & ((d[:-1] * d[1:]).sum(axis=1) < -0.5)) + 1
    pick = np.sort(np.concatenate([np.arange(len(c)), turns]))             # these points twice
    starts = np.concatenate([[0], np.cumsum(lengths)[:-1]])
    starts = np.sort(np.concatenate([starts + np.searchsorted(turns, starts), turns + np.arange(1, len(turns) + 1)]))
    return c[pick], np.diff(np.append(starts, len(pick))), *(v[pick] for v in values)


def line_mesh(d):
    """(vertices, side faces, end faces): each line a tube with rounded sides, as it is squeezed out."""
    c, n, width, height = split_turns(d["coords"].astype(float), d["lengths"], d["width"], d["height"])
    half_w, half_h = width * 0.53, height * 0.54                # slightly over half: lines fuse with their neighbors
    first = np.concatenate([[0], np.cumsum(n)[:-1]])
    last = first + n - 1
    line = np.repeat(np.arange(len(n)), n)
    grow = 1 + 0.003 * (line % 5)                               # lines printed twice in one place: no equal faces,
    half_w, half_h = half_w * grow, half_h * grow               # which would render as dark noise
    joined = line[1:] == line[:-1]                              # point i and i + 1 are on the same line

    seg = unit(np.diff(c, axis=0))
    seg[~joined] = 0
    before, after = np.zeros_like(c), np.zeros_like(c)
    before[1:], after[:-1] = seg, seg
    closed = ((np.linalg.norm(c[first] - c[last], axis=1) < 0.01)
              & ((before[last] * after[first]).sum(axis=1) > -0.5))
    before[first[closed]], after[last[closed]] = before[last[closed]], after[first[closed]]
    along = unit(before + after)

    side = np.column_stack([along[:, 1], -along[:, 0], np.zeros(len(c))])
    size = np.linalg.norm(side, axis=1, keepdims=True)
    side = np.where(size > 1e-6, side / np.maximum(size, 1e-9), [1.0, 0, 0])      # a vertical line
    up = np.cross(side, along)
    # a corner is as wide as the lines that meet there
    one = np.where(np.any(after, axis=1)[:, None], after, before)
    half_w = half_w / np.clip((along * one).sum(axis=1), 0.5, 1)

    a = (np.arange(SIDES) + 0.5) / SIDES * 2 * math.pi
    across, high = (np.sign(f) * np.abs(f) ** 0.8 for f in (np.cos(a), np.sin(a)))
    center = c - [0, 0, 1] * height[:, None] / 2           # the nozzle is at the top of the line
    v = (center[:, None] + side[:, None] * (across * half_w[:, None])[..., None]
         + up[:, None] * (high * half_h[:, None])[..., None])
    i, j = np.flatnonzero(joined)[:, None] * SIDES, np.arange(SIDES)
    k = (j + 1) % SIDES
    faces = np.stack([i + j, i + k, i + SIDES + k, i + SIDES + j], axis=-1).reshape(-1, 4)
    ends = np.concatenate([first[:, None] * SIDES + j[::-1], last[:, None] * SIDES + j])
    return v.reshape(-1, 3), faces, ends


def add_mesh(scene, vertices, faces, ends, material):
    m = bpy.data.meshes.new("print")
    m.vertices.add(len(vertices))
    m.vertices.foreach_set("co", vertices.astype(np.float32).ravel())
    m.loops.add(faces.size + ends.size)
    m.loops.foreach_set("vertex_index", np.concatenate([faces.ravel(), ends.ravel()]).astype(np.int32))
    m.polygons.add(len(faces) + len(ends))
    m.polygons.foreach_set("loop_start", np.concatenate(
        [np.arange(len(faces)) * 4, faces.size + np.arange(len(ends)) * SIDES]).astype(np.int32))
    m.polygons.foreach_set("use_smooth", np.repeat([True, False], [len(faces), len(ends)]))
    m.update(calc_edges=True)
    m.materials.append(material)
    scene.collection.objects.link(bpy.data.objects.new("print", m))


def material(name, color, roughness, specular=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    shader = m.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = specular
    return m


def let_light_through(m, color):
    nodes, links = m.node_tree.nodes, m.node_tree.links
    translucent = nodes.new("ShaderNodeBsdfTranslucent")
    translucent.inputs[0].default_value = (*color, 1)
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.45
    links.new(nodes["Principled BSDF"].outputs[0], mix.inputs[1])
    links.new(translucent.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], nodes["Material Output"].inputs[0])


# style: floor (color, roughness, specular), surroundings (color, strength), and the lights:
# (degrees from the camera, elevation, distance, power, size, color); distances and sizes are
# relative to the print
STYLES = {
    "photo": {"floor": ((0, 0, 0), 1.0, 0.0), "world": ((0.55, 0.6, 0.7), 0.012), "exposure": 0.2,
              "lights": [(-28, 58, 2.0, 44, 0.75, (1, 0.98, 0.95)), (75, 35, 2.4, 12, 0.8, (1, 0.98, 0.96)),
                         (-80, 25, 2.4, 5, 0.8, (1, 1, 1)), (-10, 2, 2.6, 5, 1.0, (1, 1, 1))]},
    "studio": {"floor": ((0.62, 0.61, 0.59), 0.7, 0.2), "world": ((0.95, 0.97, 1.0), 0.45), "exposure": 0.0,
               "lights": [(-62, 42, 2.2, 42, 1.0, (1, 0.97, 0.93)), (80, 30, 2.6, 7, 1.4, (0.9, 0.95, 1))]},
    "lamp": {"floor": ((0.05, 0.035, 0.025), 0.55, 0.25), "world": ((0.55, 0.6, 0.7), 0.012), "exposure": 0.0,
             "lights": [(70, 40, 2.2, 7, 1.2, (0.75, 0.85, 1))]},
}
# a flat print shows its lines under a low light from behind
FLAT_LIGHTS = [(118, 24, 2.0, 62, 0.7, (1, 0.96, 0.9)), (-100, 40, 2.4, 9, 1.4, (0.8, 0.88, 1))]


def on_sphere(azimuth, elevation, distance):
    return Vector((math.cos(elevation) * math.cos(azimuth), math.cos(elevation) * math.sin(azimuth),
                   math.sin(elevation))) * distance


def look_at(obj, target):
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()


def camera_distance(points, center, azimuth, elevation, lens_x, lens_y):
    """The distance at which every point is in the picture; lens_x, lens_y: half its width and height / focal length."""
    toward = np.array(on_sphere(azimuth, elevation, 1))
    right = np.array([-math.sin(azimuth), math.cos(azimuth), 0])
    p = points - np.array(center)
    near = p @ toward
    return max((near + np.abs(p @ right) / lens_x).max(), (near + np.abs(p @ np.cross(toward, right)) / lens_y).max())


def main(lines_file, job_file):
    with open(job_file, encoding="utf-8") as f:
        job = json.load(f)
    d = np.load(lines_file)
    style = STYLES[job["style"]]
    azimuth, elevation = math.radians(job["azimuth"]), math.radians(job["elevation"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    plastic = material("plastic", job["color"], 0.38)
    if job["style"] == "lamp":
        let_light_through(plastic, [v * w for v, w in zip(job["color"], (1, 0.8, 0.55))])
    vertices, faces, ends = line_mesh(d)
    add_mesh(scene, vertices, faces, ends, plastic)

    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    center, size = Vector((lo + hi) / 2), float((hi - lo).max())

    bpy.ops.mesh.primitive_plane_add(size=size * 400, location=(center.x, center.y, min(0.0, float(lo[2]))))
    color, roughness, specular = style["floor"]
    bpy.context.object.data.materials.append(material("floor", color, roughness, specular))
    world = bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (*style["world"][0], 1)
    background.inputs[1].default_value = style["world"][1]

    lights = FLAT_LIGHTS if job["flat"] and job["style"] == "photo" else style["lights"]
    for turn, up, distance, power, width, color in lights:
        light = bpy.data.lights.new("light", "AREA")
        light.energy, light.size, light.color = power * size ** 2, width * size, color
        obj = bpy.data.objects.new("light", light)
        scene.collection.objects.link(obj)
        obj.location = center + on_sphere(azimuth + math.radians(turn), math.radians(up), distance * size)
        look_at(obj, center)
        obj.visible_camera = False
    if job["style"] == "lamp":
        bulb = bpy.data.lights.new("bulb", "POINT")
        bulb.energy, bulb.color, bulb.shadow_soft_size = 30 * size ** 2, (1, 0.55, 0.22), size * 0.1
        obj = bpy.data.objects.new("bulb", bulb)
        scene.collection.objects.link(obj)
        obj.location = center

    width, height = job["size"]
    camera = bpy.data.cameras.new("camera")
    camera.lens, camera.sensor_width, camera.sensor_fit = 85, 36, "HORIZONTAL"
    obj = bpy.data.objects.new("camera", camera)
    scene.collection.objects.link(obj)
    scene.camera = obj
    half = camera.sensor_width / 2 / camera.lens
    distance = camera_distance(vertices, center, azimuth, elevation, half * 0.8, half * height / width * 0.8)
    camera.clip_start, camera.clip_end = distance / 1000, distance * 1000
    obj.location = center + on_sphere(azimuth, elevation, distance)
    look_at(obj, center)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = job["samples"]
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = style["exposure"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = job["output"]
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
