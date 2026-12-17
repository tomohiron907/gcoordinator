Printers and start/end G-code
=============================

Choosing the printer
--------------------

The printer is the only thing you must give. Its name is the name of an OrcaSlicer printer profile:

.. code-block:: python

    import gcoordinator as gc

    print(gc.list_machines(search="a1 mini"))   # ['Bambu Lab A1 mini 0.2 nozzle', 'Bambu Lab A1 mini 0.4 nozzle', ...]
    print(gc.list_vendors())                    # vendors, e.g. 'BBL', 'Creality', 'Prusa'
    print(gc.list_filaments("Bambu Lab A1 mini 0.4 nozzle"))
    print(gc.list_bed_types())

A misspelled name is an error that suggests the closest names. The printer's profile is
downloaded the first time it is used and cached.

From the profile, gcoordinator takes the start and end G-code, the bed size and shape, the printable
height, the nozzle diameter, and the default values of the settings.

Start and end G-code
--------------------

The G-code begins with the printer's start G-code (heating, homing, leveling, purging) and ends
with its end G-code, as a slicer's would. To see them:

.. code-block:: python

    gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")

To use your own start and end G-code for one print, give the G-code text:

.. code-block:: python

    import numpy as np

    t = np.linspace(0, 2 * np.pi, 100)
    paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 0.2))]
    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle",
                     start_gcode="G28\nG1 Z5 F3000\n", end_gcode="M104 S0\nM140 S0\n")

To change them for good, save them as ``start_gcode.txt`` and ``end_gcode.txt`` in the directory
``gc.machines.override_dir("Bambu Lab A1 mini 0.4 nozzle")``.

Modified and other printers
---------------------------

A modified printer, for example an A1 mini with a 1.2 mm nozzle, is defined by a directory
``gc.machines.override_dir("A1 mini 1.2")`` with a ``machine.json`` naming the printer it is based on
and what differs (``bed_size``, ``printable_height``, ``nozzle_diameter``):

.. code-block:: text

    {"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}

The start/end G-code and everything else come from that printer; ``start_gcode.txt`` or
``end_gcode.txt`` in the same directory replace them. It is then used as ``machine="A1 mini 1.2"``.

A printer OrcaSlicer does not know is defined the same way, by a directory
``gc.machines.override_dir("My Printer")`` with ``start_gcode.txt``, ``end_gcode.txt`` and:

.. code-block:: text

    {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}
