Infill
======

:class:`~gcoordinator.Infill` fills a region with lines. The region is given by closed Paths at the
layer's height; the infill is printed at the same height. Each method returns a list of Paths,
ordered to keep the travels short.

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    t = np.linspace(0, 2 * np.pi, 100)
    z = np.full_like(t, 0.2)
    outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z)
    hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z)

    infill = gc.Infill.gyroid([outer, hole], spacing=5)
    layer = [outer, hole, infill]

Regions with holes
------------------

A list of Paths is one region, by the even-odd rule: ``[outer, hole]`` fills the ring between the two
circles and leaves the hole empty. (Two separate calls would fill the hole too.) Islands inside
holes work the same way: every Path that crosses a line toggles inside and outside.

Keeping the infill off the walls
--------------------------------

The infill reaches the boundary line itself, which is the center line of the wall. To leave room
for the walls, shrink the region with :meth:`~gcoordinator.Transform.offset`: the outer boundary
inward, the hole outward, by about a nozzle diameter.

.. code-block:: python

    region = [gc.Transform.offset(outer, -0.4), gc.Transform.offset(hole, 0.4)]
    infill = gc.Infill.gyroid(region, spacing=5)

Patterns
--------

``spacing`` is the distance between the lines (or surfaces) in mm.

.. list-table::
   :widths: 1 1 1

   * - .. figure:: ../_static/images/infill_line.png
          :width: 200

          ``line(boundary, spacing=1, angle=np.pi/4)``
     - .. figure:: ../_static/images/infill_grid.png
          :width: 200

          ``grid(boundary, spacing=1)``
     - .. figure:: ../_static/images/infill_triangle.png
          :width: 200

          ``triangle(boundary, spacing=1)``
   * - .. figure:: ../_static/images/infill_gyroid.png
          :width: 200

          ``gyroid(boundary, spacing=1, iso_level=0)``
     - .. figure:: ../_static/images/infill_schwartz_p.png
          :width: 200

          ``schwartz_p(boundary, spacing=1, iso_level=0)``
     - .. figure:: ../_static/images/infill_implicit.png
          :width: 200

          ``implicit(boundary, f, grid_step=0.4)``

``gyroid`` and ``schwartz_p`` are 3D surfaces cut at the layer's height, so they change from layer to
layer and hold together in 3D. ``iso_level`` shifts the surface (gyroid: -1 to 1).

``line`` prints its lines in alternating directions. To cross the lines from layer to layer, turn
them every other layer:

.. code-block:: python

    for layer in range(4):
        infill = gc.Infill.line(region, spacing=2, angle=np.pi / 4 + layer * np.pi / 2)

Your own pattern
----------------

``implicit`` follows the zero contour of any function ``f(X, Y, z)``. ``X`` and ``Y`` are numpy grids
(meshgrid) covering the region, and ``z`` is the layer's height; return an array like ``X``.
``grid_step`` is the grid spacing in mm (smaller: finer and slower).

.. code-block:: python

    def waves(X, Y, z):
        return np.sin(X / 2) - Y / 8

    infill = gc.Infill.implicit(region, waves, grid_step=0.3)

Settings of the infill
----------------------

The infill does not take the settings of the boundary Paths. Keyword arguments are Path settings set
on every infill Path:

.. code-block:: python

    infill = gc.Infill.grid(region, spacing=4, print_speed=60, extrusion_multiplier=0.9)
