gcoordinator
============

**gcoordinator** is a Python library for 3D printing (FDM): you write the paths of the nozzle as
coordinates, and it turns them into G-code for your printer. There is no slicer between your code
and the printer, so anything you can compute can be printed: spirals, lattices, textures, layers
that are not flat.

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    t = np.linspace(0, 2 * np.pi, 100)
    for layer in range(40):
        z = np.full_like(t, (layer + 1) * 0.2)
        outer = gc.Path(30 * np.cos(t), 30 * np.sin(t), z, print_speed=30)
        hole = gc.Path(10 * np.cos(t), 10 * np.sin(t), z, print_speed=30)
        paths += [outer, hole]
        paths.append(gc.Infill.gyroid([outer, hole], spacing=5))

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
    gcode.save("cylinder.gcode")

.. image:: _static/images/first_print_iso.png
   :width: 320
   :alt: a ring with gyroid infill

- **Your printer, ready to use**: the start/end G-code, bed size and default temperatures and
  speeds come from the `OrcaSlicer <https://github.com/SoftFever/OrcaSlicer>`_ profiles of
  thousands of printers and filaments. Bambu Lab printers also get a ``.gcode.3mf`` file to send
  with Bambu Connect.
- **Checked before printing**: points outside the bed stop the export; ``gcode.report()`` and
  ``python -m gcoordinator check`` tell the size, time and filament, and warn about lines printed
  in the air, layers spaced wrongly and collisions. ``gc.save_image()`` draws the print without a viewer.
- **Made for coding agents too**: the whole API fits in one page that comes with the package
  (``python -m gcoordinator guide``), so an AI coding agent can write and check prints on its own.

There is also **G-coordinator**, a desktop app with an editor and a 3D preview (see
:doc:`guides/gui`).

.. toctree::
   :maxdepth: 1
   :caption: Getting started

   installation
   tutorials/pre_start_readings
   tutorials/first_print

.. toctree::
   :maxdepth: 1
   :caption: Tutorials

   tutorials/tutorial_1
   tutorials/tutorial_2
   tutorials/tutorial_3
   tutorials/tutorial_4
   tutorials/tutorial_5
   tutorials/tutorial_6
   tutorials/infill
   tutorials/transform
   tutorials/travel
   tutorials/checking
   tutorials/non_planar
   tutorials/bambu

.. toctree::
   :maxdepth: 1
   :caption: Guides

   guides/coding_agents
   guides/migration
   guides/gui

.. toctree::
   :maxdepth: 2
   :caption: Reference

   gcoordinator
   release_notes

* :ref:`genindex`
* :ref:`search`
