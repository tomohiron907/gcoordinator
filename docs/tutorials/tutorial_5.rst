Start, End G-code
====================

G-coordinator (GUI application) 
-------------------------------


The configuration of the Start and End G-code is done within the window that pops up when you press the "machine_settings" button above the print settings.

.. image:: ../_static/tutorials/5/machine_settings_button.png
   :scale: 70 %


In each field, you can simply copy and paste the Start and End G-code used by your usual slicer, for example.

After making these configuration changes, it is necessary to restart the software.

.. image:: ../_static/tutorials/5/machine_settings.png
   :scale: 100 %

gcoordinator (Python library)
-----------------------------

The library takes the Start and End G-code from your printer's
`OrcaSlicer <https://github.com/SoftFever/OrcaSlicer>`_ profile. Name the printer when creating the G-code:

.. code-block:: python

    import gcoordinator as gc

    # Create paths and store them in paths

    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
    gcode.save("path/to/output.gcode")

Find the name with ``gc.list_machines(search="a1 mini")`` and check the G-code with
``gc.show_machine_gcode("Bambu Lab A1 mini 0.4 nozzle")``.

To use your own Start and End G-code for one print, give the G-code text:

.. code-block:: python

    with open("path/to/start_gcode.txt") as f:
        start = f.read()
    with open("path/to/end_gcode.txt") as f:
        end = f.read()
    gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle",
                     start_gcode=start, end_gcode=end)
    gcode.save("path/to/output.gcode")

To change them permanently, save them as ``start_gcode.txt`` and ``end_gcode.txt`` in
``gc.machines.override_dir("Bambu Lab A1 mini 0.4 nozzle")``.

A modified printer, for example an A1 mini with a 1.2 mm nozzle, is defined by a directory
``gc.machines.override_dir("A1 mini 1.2")`` containing a ``machine.json`` that names the printer it is
based on and what differs (``bed_size``, ``printable_height`` and/or ``nozzle_diameter``):

.. code-block:: JSON

    {"inherits": "Bambu Lab A1 mini 0.8 nozzle", "nozzle_diameter": 1.2}

The start/end G-code and everything else come from that printer; ``start_gcode.txt`` or
``end_gcode.txt`` in the same directory replace them. It is then used with ``machine="A1 mini 1.2"``.

A printer OrcaSlicer does not know is defined by a directory ``gc.machines.override_dir("My Printer")``
containing ``start_gcode.txt``, ``end_gcode.txt`` and ``machine.json``:

.. code-block:: JSON

    {"bed_size": [220, 220], "printable_height": 250, "nozzle_diameter": 0.4}

It is then used with ``machine="My Printer"``.
