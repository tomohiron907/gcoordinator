"""
Machine profiles: pick a printer by name and get its start/end G-code.

    gcode = gcoordinator.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")

Start/end G-code comes from OrcaSlicer's printer profiles (downloaded on first
use and cached) or from local override files. See profile.py for details.
"""

from gcoordinator.machines.orca import MachineProfileError
from gcoordinator.machines.profile import (
    MachineProfile,
    get_machine,
    list_machines,
    list_vendors,
    override_dir,
    show_machine_gcode,
)

__all__ = [
    "MachineProfile",
    "MachineProfileError",
    "get_machine",
    "list_machines",
    "list_vendors",
    "override_dir",
    "show_machine_gcode",
]
