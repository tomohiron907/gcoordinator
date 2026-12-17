Your first print
================

This page goes through the whole flow once: write the paths, check them, and write the G-code.
The following pages explain each part.

Write the paths
---------------

A print is a list of :class:`~gcoordinator.Path` objects, printed in order. Each Path is a
polyline: arrays of x, y and z coordinates in mm. This script makes a ring, 60 mm wide and 8 mm
high, with a hole and gyroid infill:

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    t = np.linspace(0, 2 * np.pi, 100)
    for layer in range(40):
        z = np.full_like(t, (layer + 1) * 0.2)         # layer k at (k + 1) x 0.2 mm
        outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)
        hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)
        paths += [outer, hole]
        paths.append(gc.Infill.gyroid([outer, hole], spacing=5))   # the hole stays empty

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")

``machine`` names your printer; find its name with ``gc.list_machines(search="a1 mini")``.

Check it
--------

Before printing, look at what will be printed:

.. code-block:: python

    r = gcode.report()
    print(r["size"], r["layers"], r["time"], r["filament_g"])
    print(r["errors"], r["warnings"])
    gc.save_image(gcode, "ring.png")

.. image:: ../_static/images/first_print_iso.png
   :width: 320
   :alt: the ring, drawn by gc.save_image

The same from the command line, with images of three views:

.. code-block:: bash

    python -m gcoordinator check ring.py --images check/

See :doc:`checking`.

Write the G-code
----------------

.. code-block:: python

    gcode.save("ring.gcode")           # any printer
    gcode.save("ring.gcode.3mf")       # Bambu Lab printers: send it with Bambu Connect

Copy ``ring.gcode`` to the printer (SD card, OctoPrint, ...) and print. The G-code starts with the
printer's own start G-code, so it heats, homes and levels as it would with a slicer.
