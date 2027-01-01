"""
gcoordinator: write 3D printing paths in Python and turn them into G-code.

The whole API, its rules and common mistakes are in one page: gc.guide()
prints it (also: python -m gcoordinator guide). Coding agents: read it
before writing code; the source does not need to be read.

Example::

    import numpy as np
    import gcoordinator as gc

    t = np.linspace(0, 2 * np.pi, 100)
    paths = []
    for layer in range(40):
        z = np.full_like(t, (layer + 1) * 0.2)
        wall = gc.Path(20 * np.cos(t), 20 * np.sin(t), z, print_speed=30)
        paths.append(wall)
        paths.append(gc.Infill.gyroid(wall, spacing=5))

    gc.preview(paths)
    gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle").save("cylinder.gcode")
"""

from gcoordinator.path      import Path, Travel, sort_paths
from gcoordinator.transform import Transform
from gcoordinator.infill    import Infill
from gcoordinator.gcode     import GCode, PrintableAreaError
from gcoordinator.settings  import Settings, SettingsError, resolve_settings, show_settings, list_bed_types
from gcoordinator.machines  import (MachineProfileError, list_filaments, list_machines, list_vendors,
                                    show_machine_gcode)
from gcoordinator.preview   import preview
from gcoordinator.image     import save_image
from gcoordinator._render   import render, RenderError
from gcoordinator._guide    import guide



def __getattr__(name):
    # names of gcoordinator 0.x: explain what replaced them
    from gcoordinator import _v0
    _v0.raise_if_removed("module", name)
    raise AttributeError(f"module 'gcoordinator' has no attribute '{name}'")


__all__ = [
    "Path", "Travel", "sort_paths", "Transform", "Infill", "GCode", "PrintableAreaError", "preview",
    "save_image", "render", "RenderError",
    "Settings", "SettingsError", "MachineProfileError", "resolve_settings", "show_settings",
    "list_machines", "list_vendors", "list_filaments", "list_bed_types", "show_machine_gcode",
    "guide",
]
