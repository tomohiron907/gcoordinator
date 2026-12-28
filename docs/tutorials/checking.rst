Checking before printing
========================

gcoordinator prints exactly the lines you give it: there is no slicer to catch a wall that floats
in the air or layers spaced differently from the layer height. These tools find such problems
before you print.

The report
----------

``gcode.report()`` returns what the G-code would print, as a dict that can be saved as JSON. It writes
nothing and does not raise:

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    paths = []
    t = np.linspace(0, 2 * np.pi, 200)
    for layer in range(150):
        z = (layer + 1) * 0.2
        r = 18 + 6 * np.sin(z / 6) + 1.2 * np.sin(6 * t + z / 4)
        paths.append(gc.Path(r * np.cos(t), r * np.sin(t), np.full_like(t, z)))

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
    r = gcode.report()
    print(r["size"], r["layers"], r["time"], r["filament_g"])   # [x, y, z] mm, count, "1h 2m 3s", g
    for problem in r["errors"] + r["warnings"]:
        print(problem["code"], problem["path"], problem["point"], problem["message"])

==================  =======================================================================
Key                 Value
==================  =======================================================================
``size``            ``[x, y, z]``: the size of the object in mm
``bbox``            ``{"min": [x, y, z], "max": [x, y, z]}`` in object coordinates
``layers``          number of layers
``paths``           number of Paths; ``points``: number of points
``time``            estimated printing time, as text; ``time_s``: in seconds (at the set speeds,
                    without acceleration: the printer may take longer)
``filament_mm``     filament length; ``filament_g``: its weight
``machine``         the printer; ``filament``: the filament preset
``errors``          problems that stop the export (``save()`` raises)
``warnings``        problems that print, but maybe badly
``ok``              ``True`` when there are no errors
``schema``          the version of this format (1)
==================  =======================================================================

Each error and warning is a dict: ``code``, ``message`` (what is wrong and what to change),
``count``, and ``path`` / ``point`` (the index of the first Path / point concerned, or ``None``).

Errors and warnings
-------------------

``outside_printable_area`` (error)
    A point or a travel is outside the printable area, at or below z = 0, or above the printable
    height.

``collision``
    A line is lower than material printed before it: the nozzle would run into the print. Print the
    lower parts first.

``unsupported``
    Nothing is under a line for more than ``max_bridge`` mm (default 10): it is printed in the air.
    Shorter bridges, and sparse infill resting on the layers below, are not reported.

``layer_too_thick`` / ``layer_too_thin``
    A line is farther from / closer to the material under it than its ``layer_height``, by more than
    ``thickness_tolerance`` (default 0.5, that is 50 %): too little or too much filament. Space the
    layers by ``layer_height``, or set ``layer_height`` to the real spacing.

``volumetric_speed``
    A Path needs more filament per second than the filament can melt; lower its ``print_speed``.

The lines are not checked layer by layer: every part of every line is measured against what is
printed before it, in printing order. So layers that are not flat are checked the same way (see
:doc:`non_planar`). The thresholds are arguments:

.. code-block:: python

    r = gcode.report(thickness_tolerance=0.3, max_bridge=20)

A warning can be intended (a designed bridge, a squished first layer): decide, do not just silence it.

Images
------

:func:`~gcoordinator.save_image` draws the lines into a PNG file, without a viewer:

.. code-block:: python

    gc.save_image(paths, "vase.png")                         # from the front and above, like gc.preview()
    gc.save_image(paths, "vase_top.png", view="top")         # from above, with a grid
    gc.save_image(paths, "vase_front.png", view="front")     # from the front; the bed is a dark line
    gc.save_image(paths, "layer.png", view="top", z_range=(1.0, 1.2))   # some heights only

.. list-table::
   :widths: 1 1 1

   * - .. figure:: ../_static/images/check_iso.png
          :width: 200

          ``view="iso"``
     - .. figure:: ../_static/images/check_front.png
          :width: 200

          ``view="front"``
     - .. figure:: ../_static/images/check_layer.png
          :width: 200

          ``view="top", z_range=(0.4, 0.4)``

``view`` is ``"iso"``, ``"top"`` (x right, y up), ``"front"`` (from -y: x right, z up) or ``"side"``
(from +x: y right, z up). The top, front and side views have grid lines every 1, 10 or 50 mm (for
drawings up to 20 mm, up to 200 mm, and larger). The call returns the file, the view, the scale
(``mm_per_pixel``) and the grid spacing (``grid_mm``). Other arguments: ``size`` (pixels, 800),
``color`` and ``background`` (white on dark grey, as in the 3D preview; ``None``: transparent) and ``grid``. ``paths`` may also be a GCode.

In 3D
-----

``gc.preview(paths)`` (or ``gc.preview(gcode)``) shows the lines in 3D, to turn and zoom, with
sliders to go through the Paths and along the last one. It opens a tab in your browser;
running the script again updates that tab. (In the G-coordinator app, the lines show in the app.) The
viewer runs on your computer only (``http://127.0.0.1:5164``), and stops after an hour without use.

.. code-block:: bash

    python -m gcoordinator view vase.py

``view`` runs a script and shows what it passes to ``gc.preview()``, or else the last GCode it
makes. The environment variable ``GCOORDINATOR_PREVIEW`` chooses where ``gc.preview()`` shows the
lines: ``browser`` (the default), ``vscode`` (the gcoordinator VS Code extension), ``auto`` (the
extension when it runs, else the browser) or ``none``.

From the command line
---------------------

``python -m gcoordinator check`` runs a script and reports every GCode it makes; the script does not
need to save it. For the vase above, saved as ``vase.py``:

.. code-block:: bash

    python -m gcoordinator check vase.py --images check/

.. code-block:: text

    vase.py: 1 GCode
    GCode 1: Bambu Lab A1 mini 0.4 nozzle, Bambu PLA Basic @BBL A1M
      size      50.163 x 48.352 x 29.8 mm  (x -25.081..25.081, y -24.176..24.176, z 0.2..30)
      layers    150   paths 150   points 30000
      time      1m 32s   filament 600.4 mm, 1.82 g
      errors    none
      warnings  none
      image     check/vase_iso.png
      image     check/vase_top.png
      image     check/vase_front.png
    OK

- ``--images DIR`` writes the iso, top and front images.
- ``--json`` prints the reports as JSON: ``{"ok", "script_error", "gcodes": [report, ...]}``.
- ``--thickness-tolerance`` and ``--max-bridge`` are the thresholds of the report.
- The exit status is 1 when there are errors, the script fails (its traceback is shown, and the
  GCodes made before are still reported) or makes no GCode.

The script's own output goes to standard error, so standard output holds only the report.
