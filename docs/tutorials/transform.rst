Moving, rotating, scaling, offsetting
=====================================

:class:`~gcoordinator.Transform` makes new Paths from existing ones. Each method takes a Path or a
(nested) list of Paths, returns the same shape, and keeps the settings of each Path.

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    x = np.array([0, 10, 10, 0, 0], dtype=float)
    y = np.array([0, 0, 10, 10, 0], dtype=float)
    square = gc.Path(x, y, np.full(5, 0.2), print_speed=30)

    moved = gc.Transform.move(square, x=15)                                     # mm
    turned = gc.Transform.rotate(square, np.pi / 6, center=(5, 5))             # radians, counterclockwise
    smaller = gc.Transform.scale(square, 0.5)                                   # x and y; z stays
    bigger = gc.Transform.offset(square, 1)                                     # 1 mm outward

.. image:: ../_static/images/transform.png
   :width: 480
   :alt: a square: as it is, moved, rotated, scaled and offset

- ``move(paths, x=0, y=0, z=0)``: translates.
- ``rotate(paths, angle, center=(0, 0))``: turns around a vertical axis through ``center``,
  counterclockwise, by ``angle`` radians.
- ``scale(paths, sx, sy=None, sz=1, center=(0, 0))``: ``sy`` is ``sx`` when not given; z is not scaled
  unless ``sz`` is given, so the layers keep their height.
- ``offset(paths, distance)``: moves each point sideways in the XY plane by ``distance`` mm. A closed
  Path (its first point is its last) grows with a positive distance and shrinks with a negative
  one. An open Path moves to the right of its direction of travel with a positive distance.

A whole layer, or a whole object, is transformed at once:

.. code-block:: python

    layer = [square, gc.Transform.offset(square, -0.4)]
    copies = [gc.Transform.move(layer, x=dx) for dx in (0, 20, 40)]
