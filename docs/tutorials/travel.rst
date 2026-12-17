Travels, retraction and order
=============================

Between two Paths the nozzle travels, without printing, from the end of one to the start of the
next, as a straight ``G0`` move at ``travel_speed``.

Retraction and z hop
--------------------

``retraction`` pulls the filament back before a travel, so it does not ooze and leave strings;
``z_hop`` lifts the nozzle during the travel. Both are off by default; turn them on for the whole
object or for some Paths:

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    t = np.linspace(0, 2 * np.pi, 100)
    paths = []
    for layer in range(10):
        z = np.full_like(t, (layer + 1) * 0.2)
        for cx in (-20, 20):                          # two towers: a travel between them on every layer
            paths.append(gc.Path(cx + 5 * np.cos(t), 5 * np.sin(t), z))

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle",
                     settings={"retraction": True, "z_hop": True})

The distances come from the presets (``retraction_distance``, ``unretraction_distance``,
``z_hop_distance``). Travels shorter than ``retraction_minimum_travel`` (from the printer, e.g. 1 mm)
are made without retraction and z hop, so turning retraction on for the whole object does not slow
down infill.

The settings of a Path apply to the travel **after** it: ``retraction``, ``z_hop``, ``travel_speed`` and
``travel_path``.

The route of a travel
---------------------

``travel_path`` makes the travel after a Path go through points of your choice, given as a
:class:`~gcoordinator.Travel`, before it goes to the start of the next Path. For example, up and over
instead of straight across:

.. code-block:: python

    first, second = paths[0], paths[1]
    a, b = first.end, second.start                        # (x, y, z) of the last / first point
    # up above the end, over the middle, down above the next start
    first.travel_path = gc.Travel([a[0], (a[0] + b[0]) / 2, b[0]], [a[1], 0, b[1]], [5, 8, 5])

The heights of a Travel are used as they are: no z hop is added. The moves between its points are
straight lines, so to leave a Path or reach the next one vertically, add the point above it. A
Travel is not printed: it does not go into the list of Paths.

The order of the Paths
----------------------

Paths are printed in the order of the list. :func:`~gcoordinator.sort_paths` reorders them to make
the travels short (nearest neighbor, starting with the first Path):

.. code-block:: python

    layer = paths[:2]
    ordered = gc.sort_paths(layer)
    zigzag = gc.sort_paths(layer, allow_reverse=True)      # may also print a Path backwards

``allow_reverse=True`` prints a Path end first when its end is closer; the infill methods sort their
lines this way, so the lines are printed in alternating directions.
