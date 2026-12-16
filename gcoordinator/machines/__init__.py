"""
Machine profiles: pick a printer by name and get its start/end G-code.

    gcode = gcoordinator.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")

The printer is required. Its start/end G-code, bed size and nozzle diameter
come from OrcaSlicer's printer profiles (downloaded on first use and cached);
start/end G-code can be replaced by local files, and printers OrcaSlicer does
not know are defined with machine.json. See profile.py for details.
"""

from gcoordinator.machines.orca import MachineProfileError
from gcoordinator.machines.profile import (
    MachineProfile,
    get_machine,
    list_filaments,
    list_machines,
    list_vendors,
    override_dir,
    show_machine_gcode,
)

__all__ = [
    "MachineProfile",
    "MachineProfileError",
    "get_machine",
    "list_filaments",
    "list_machines",
    "list_vendors",
    "override_dir",
    "show_machine_gcode",
]
