"""
A cylinder with a hole, with gyroid infill.

Run from this directory:  python cylinder.py
"""
import numpy as np
import gcoordinator as gc

settings = gc.Settings.load("settings.json")   # Bambu Lab A1 mini, Bambu PLA Basic

paths = []
t = np.linspace(0, 2 * np.pi, 100)
for layer in range(40):
    z = np.full_like(t, (layer + 1) * 0.2)
    outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)   # outer wall
    hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)    # wall of the hole
    paths.append(outer)
    paths.append(hole)
    # the boundary [outer, hole] is one region: the hole stays empty
    paths.append(gc.Infill.gyroid([outer, hole], infill_distance=5))

gc.preview(paths)

gcode = gc.GCode(paths, settings)
gcode.save("cylinder.gcode")
