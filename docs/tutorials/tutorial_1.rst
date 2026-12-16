Simple Rectangle
=================

Let's write code to draw a rectangle on a plane. 

.. image:: ../_static/tutorials/1/rectangle_path.png
    :scale: 50 %
    :alt: rectangle path



First, let's import the gcoordinator library:

.. code-block:: python

    import gcoordinator as gc   

The coordinates for the nozzle's movement are (0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0), and (0, 0, 0). 
Considering the starting and ending points, we'll sequentially move through these five coordinates.

In gcoordinator, it is necessary to have coordinate sequences for x, y, and z. 
Therefore, we'll create coordinate sequences like the following. 

.. code-block:: python

    x = [0, 10.0, 10.0, 0, 0]
    y = [0, 0, 10.0, 10.0, 0]
    z = [0.2, 0.2, 0.2, 0.2, 0.2]


The z coordinate is the height of the layer: the first layer is printed at 0.2 mm.
From these sequences, we'll create the nozzle path.

.. code-block:: python

    rectangle = gc.Path(x, y, z)

A Path is printed from its first point to its last, so the first point is repeated at the end
to close the rectangle.
We'll add the created path to a list called "paths", which holds every Path to print, in printing order.

.. code-block:: python

    paths = []
    paths.append(rectangle)   

Passing paths to gc.preview() displays the preview.
The same call works with both the G-coordinator app and the gcoordinator VSCode extension.

.. code-block:: python

    gc.preview(paths)

Here is the final code to draw a rectangle on a plane:

.. code-block:: python

    import gcoordinator as gc

    paths = []

    x = [0, 10.0, 10.0, 0, 0]
    y = [0, 0, 10.0, 10.0, 0]
    z = [0.2, 0.2, 0.2, 0.2, 0.2]

    rectangle = gc.Path(x, y, z)
    paths.append(rectangle)

    gc.preview(paths)
