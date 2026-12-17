A cylinder
==========

Round shapes are made of many points. numpy computes them all at once:

.. image:: ../_static/tutorials/3/cylinder_wall.png
    :scale: 50 %
    :alt: cylinder wall

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    for layer in range(100):
        t = np.linspace(0, 2 * np.pi, 100)
        x = 10 * np.cos(t)
        y = 10 * np.sin(t)
        z = np.full_like(t, (layer + 1) * 0.2)
        paths.append(gc.Path(x, y, z))

    gc.preview(paths)

``t`` holds 100 angles from 0 to 2π. The x coordinates are the cosines of the angles times the
radius, 10 mm, and the y coordinates the sines; ``np.full_like(t, h)`` makes an array as long as
``t`` filled with the height h. The last angle, 2π, gives the same point as the first, so the
circle is closed.

Anything you can write as a formula can be printed this way. For example, a radius that changes
with the height and the angle makes a twisted, ribbed vase:

.. code-block:: python

    paths = []
    t = np.linspace(0, 2 * np.pi, 200)
    for layer in range(150):
        z = (layer + 1) * 0.2
        r = 18 + 6 * np.sin(z / 6) + 1.2 * np.sin(6 * t + z / 4)
        paths.append(gc.Path(r * np.cos(t), r * np.sin(t), np.full_like(t, z)))

.. image:: ../_static/images/check_iso.png
   :width: 320
   :alt: a ribbed vase
