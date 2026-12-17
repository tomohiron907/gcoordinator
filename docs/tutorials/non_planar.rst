Non-planar printing
===================

Slicers print flat layers. With gcoordinator the z of every point is yours, so layers can follow
a curved surface: smooth tops without stair steps, or lines that run along a shape.

.. image:: ../_static/images/non_planar.png
   :width: 320
   :alt: a plate whose top layers follow a wave

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    x = np.linspace(-20, 20, 200)
    for layer in range(15):
        for y in np.arange(-15, 15.01, 0.4):
            z = 0.2 * (layer + 1) + 0.1 * layer * (1 + np.sin(x / 4 + y / 8))   # the wave grows layer by layer
            line = gc.Path(x, np.full_like(x, y), z, print_speed=40)
            paths.append(line if layer % 2 == 0 else gc.Path(x[::-1], line.y[::-1], z[::-1], print_speed=40))

The layer height along a line
-----------------------------

The amount of filament is computed from ``layer_height``. When the layers are not evenly spaced, the
distance to the layer below changes along a line, and so must ``layer_height``: it also takes one
value per point. ``gcode.layer_thickness()`` measures that distance for every point (the height above
whatever is printed under it before), so it can be set as the layer height:

.. code-block:: python

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
    print([w["code"] for w in gcode.report()["warnings"]])      # ['layer_too_thick']

    for path, thickness in zip(gcode.paths, gcode.layer_thickness()):
        path.layer_height = thickness
    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")   # again, with the new values
    print([w["code"] for w in gcode.report()["warnings"]])      # []

``gcode.paths`` are the Paths given to GCode, in order (a nested list is flattened), so the arrays
line up with them.

Checking non-planar prints
--------------------------

``gcode.report()`` does not assume flat layers: every part of every line is measured against what
is printed before it. It warns when a line is lower than something printed earlier
(``collision``: the nozzle would hit it), when it is printed in the air (``unsupported``), and when
its distance to what is under it does not match its ``layer_height`` (see :doc:`checking`).

The nozzle is only checked at its tip: on steep slopes the side of the nozzle, or the print head,
can still hit the print. Keep the slopes gentle (the limit depends on the nozzle's shape).
