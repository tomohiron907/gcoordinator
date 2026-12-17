A rectangular wall
==================

An object is printed layer by layer: to make a wall, we stack rectangles, each one layer higher
than the one before.

.. image:: ../_static/tutorials/2/rectangle_wall.png
    :scale: 50 %
    :alt: rectangle wall

.. code-block:: python

    import gcoordinator as gc

    paths = []
    for layer in range(100):
        x = [0, 10, 10, 0, 0]
        y = [0, 0, 10, 10, 0]
        z = [(layer + 1) * 0.2] * 5
        paths.append(gc.Path(x, y, z))

    gc.preview(paths)

``layer`` goes 0, 1, 2, ..., so layer k is printed at z = (k + 1) x 0.2 mm: the first layer at
0.2 mm, the second at 0.4 mm, and so on. 0.2 mm is a typical layer height.

The layers must be as far apart as the ``layer_height`` setting (0.2 mm by default for most
printers), because the amount of filament is computed from it. To print 0.3 mm layers, space them
0.3 mm apart and set ``layer_height`` to 0.3 (see :doc:`tutorial_4`).
