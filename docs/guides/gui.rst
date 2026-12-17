G-coordinator (desktop app)
===========================

G-coordinator is a desktop app for macOS and Windows with a code editor, a 3D preview and print
settings, built on the gcoordinator library: https://github.com/tomohiron907/G-coordinator/releases

.. image:: ../_static/G-coordinator_1.png
   :alt: G-coordinator

.. note::

   The current G-coordinator release is built on gcoordinator 0.x: in the app, speeds are in mm/min
   and the fan speed is 0-255, and the print settings and start/end G-code are set in the app, as
   described here. The rest of this documentation describes the library, version 1.

Print settings
--------------

The print settings panel holds the default settings of every Path.

.. image:: ../_static/tutorials/4/print_settings.png
   :alt: print settings

- ``layer_height`` is used to compute the extrusion, so it must match the spacing of the layers.
- Speeds are in mm/min; the fan speed is 0-255.
- ``origin`` is where the object's (0, 0) is on the bed: for a 200 mm x 200 mm bed, (100, 100), so
  (10, -20) in the code is printed at (110, 80).
- ``extrusion_multiplier`` scales the amount of filament.

Settings of a single Path are set in the code, for example more filament on the first layer:

.. code-block:: text

    if height == 0:
        wall.extrusion_multiplier = 1.2

Start and end G-code
--------------------

The "machine_settings" button above the print settings opens a window for the start and end G-code;
paste those of your slicer. Restart the app after changing them.

.. image:: ../_static/tutorials/5/machine_settings_button.png
   :scale: 70 %

.. image:: ../_static/tutorials/5/machine_settings.png

Exporting G-code
----------------

The "G-code export" button shows the first 1000 lines of the G-code; "Save G-code file" saves it
(type the file extension with the name).

.. image:: ../_static/tutorials/6/G-code_preview.png
   :scale: 60 %
