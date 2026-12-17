Bambu Lab printers
==================

Bambu Lab printers can print G-code from an SD card, or receive a ``.gcode.3mf`` print file over the
network from Bambu Connect. gcoordinator writes one when the file name ends in ``.gcode.3mf``:

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    t = np.linspace(0, 2 * np.pi, 100)
    paths = [gc.Path(20 * np.cos(t), 20 * np.sin(t), np.full_like(t, (k + 1) * 0.2)) for k in range(50)]

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle", filament="Bambu PLA Basic")
    gcode.save("cup.gcode.3mf")

Open the file with Bambu Connect and send it
to the printer. The file holds the G-code, the printer and filament, the estimated time and
filament use, and preview images; the printer's screen shows the layer number, progress and time
left.

- It works for the Bambu Lab printers OrcaSlicer knows (A1 mini, A1, P1S, X1 Carbon, ...). Other
  printers raise an error: save a ``.gcode`` file instead.
- Bambu Studio opens the file and shows it, but cannot print it yet.
- The safety check applies as for G-code: nothing is written when the print does not fit.
