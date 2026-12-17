Writing the G-code
==================

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    t = np.linspace(0, 2 * np.pi, 100)
    for layer in range(10):
        z = np.full_like(t, (layer + 1) * 0.2)
        wall = gc.Path(20 * np.cos(t), 20 * np.sin(t), z)
        paths += [wall, gc.Transform.offset(wall, 0.4)]     # two walls

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
    gcode.save("two_walls.gcode")
    text = gcode.to_string()            # the same G-code as a string

``GCode`` does not change the Paths given to it, so the same Paths can be written for several
printers or settings.

What the G-code contains
------------------------

- the printer's start G-code, then heating to the first Path's temperatures (unless the start
  G-code does it), its fan speed, and relative extrusion (``M83``);
- each Path as ``G1`` moves, in absolute coordinates; X, Y, Z and F values that are the same as on
  the line before are left out;
- between Paths, a ``G0`` travel, with retraction and z hop when they are on (see :doc:`travel`),
  and temperature or fan changes when the next Path has other values;
- the printer's end G-code.

The object's (0, 0) is placed at the center of the bed, or at ``origin`` when the settings give it.

The safety check
----------------

No G-code is written when a point of a Path or of a travel (including a ``travel_path`` and the
z hop) is outside the printer's printable area, at or below z = 0, or above its printable height.
:class:`~gcoordinator.PrintableAreaError` says which point, where it is and where the bed is:

.. code-block:: python

    too_big = [gc.Path(120 * np.cos(t), 120 * np.sin(t), np.full_like(t, 0.2))]
    try:
        gc.GCode(too_big, machine="Bambu Lab A1 mini 0.4 nozzle").save("too_big.gcode")
    except gc.PrintableAreaError as e:
        print(e)

To find problems that do not stop the export, such as lines printed in the air, use
``gcode.report()`` (see :doc:`checking`).

Bambu Lab printers
------------------

A file name ending in ``.gcode.3mf`` writes a Bambu Lab print file, to send with Bambu Connect
(see :doc:`bambu`):

.. code-block:: python

    gcode.save("two_walls.gcode.3mf")
