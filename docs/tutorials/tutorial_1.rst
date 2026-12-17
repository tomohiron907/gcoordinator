A rectangle
===========

Let's draw a rectangle on the bed.

.. image:: ../_static/tutorials/1/rectangle_path.png
    :scale: 50 %
    :alt: rectangle path

First, import gcoordinator (and numpy, which most prints use):

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

The nozzle goes through (0, 0), (10, 0), (10, 10), (0, 10) and back to (0, 0). gcoordinator takes
the coordinates as three sequences, one for x, one for y and one for z:

.. code-block:: python

    x = [0, 10, 10, 0, 0]
    y = [0, 0, 10, 10, 0]
    z = [0.2, 0.2, 0.2, 0.2, 0.2]

z is the height of the nozzle in mm: the first layer is printed at the layer height, 0.2 mm (z = 0
is the bed itself). From these sequences, we make a :class:`~gcoordinator.Path`:

.. code-block:: python

    rectangle = gc.Path(x, y, z)

A Path is printed from its first point to its last, so the first point is repeated at the end to
close the rectangle. All Paths to print go into a list, in printing order:

.. code-block:: python

    paths = [rectangle]

``gc.preview(paths)`` shows them in 3D in your browser (or in the G-coordinator app or the
gcoordinator VS Code extension, when one is open); ``gc.save_image(paths, "rectangle.png")`` draws
them into an image file.

.. code-block:: python

    gc.preview(paths)

The whole program:

.. code-block:: python

    import gcoordinator as gc

    x = [0, 10, 10, 0, 0]
    y = [0, 0, 10, 10, 0]
    z = [0.2, 0.2, 0.2, 0.2, 0.2]
    paths = [gc.Path(x, y, z)]

    gc.preview(paths)
