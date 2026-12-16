Print Settings
================

G-coordinator (GUI application) 
-------------------------------


The print settings currently allow you to specify the parameters as shown in the image below.

.. image:: ../_static/tutorials/4/print_settings.png
   :alt: print_settings

There are some important points to note regarding these parameters:

- layer_height: Since it is the value used to calculate the extrusion amount, it needs to be aligned with the layer pitch.
- speed: the unit is in mm/min.
- fan speed is represented by values ranging from 0 to 255.
- The origin value indicates the shift amount from the origin. In typical 3D printers, the origin is set at the front left of the bed. However, in G-coordinator, the origin is set at the center of the bed for the simplicity of writing the formulation. For example, if the bed of the 3D printer is 200mm × 200mm, the center (100, 100) is set as the origin. The coordinates (10, -20) in G-coordinator will be recorded as (110, 80) in G-code.
- extrusion_multiplier represents the filament extrusion coefficient.

These values are the basic settings applied by default to all paths for printing.

However, there are often situations where you want to specify the conditions of the 3D printer more finely. 

Such adjustments are made in the editor.

For example, let's consider a situation where you want to increase filament extrusion for the first layer to enhance bed adhesion.

In that case, you would modify the code as follows.

.. code-block:: python
    :emphasize-lines: 11, 12

    import numpy as np
    import gcoordinator as gc

    paths=[]
    for height in range(100):
        arg = np.linspace(0, 2*np.pi, 100)
        x = 10 * np.cos(arg)
        y = 10 * np.sin(arg)
        z = np.full_like(arg, (height+1) * 0.2)
        wall = gc.Path(x, y, z)
        if height == 0:
            wall.extrusion_multiplier = 1.2
        paths.append(wall)
    
    gc.preview(paths)

Additionally, you can individually configure other settings for each path, such as the retraction and printing speed.

.. code-block:: python

    if height == 0:
        wall.extrusion_multiplier = 1.2
        wall.retraction = True
        wall.print_speed = 50      # mm/s



gcoordinator (Python library)
-----------------------------

The library takes the default print settings from the presets of your printer and filament
(`OrcaSlicer <https://github.com/SoftFever/OrcaSlicer>`_ profiles). A settings file names them
and holds only the values to change:

.. code-block:: JSON

    {
        "machine": "Bambu Lab A1 mini 0.4 nozzle",
        "filament": "Bambu PETG Basic",
        "bed_type": "Cool Plate",
        "nozzle_temperature": 245,
        "print_speed": 60
    }

.. code-block:: python

    import gcoordinator as gc

    settings = gc.Settings.load("settings.json")
    gcode = gc.GCode(paths, settings)
    gcode.save("output.gcode")
    gc.show_settings(settings)   # every value in effect and where it came from

The same can be written in code:

.. code-block:: python

    settings = gc.Settings(machine="Bambu Lab A1 mini 0.4 nozzle",
                           filament="Bambu PETG Basic", nozzle_temperature=245)
    gcode = gc.GCode(paths, settings)

Values are resolved in this order, later winning: preset (printer, filament, process),
settings, Path setting. Units are mm, mm/s and °C; ``fan_speed`` is in percent.

===============================  =================================================================
Setting                          Default
===============================  =================================================================
``machine``                      (required) ``gc.list_machines(search="...")``
``filament``                     the printer's default; ``gc.list_filaments(machine)``
``bed_type``                     the printer's default; ``gc.list_bed_types()``
``origin``                       ``[x, y]``; the bed center
``layer_height``                 process preset
``print_speed``                  process preset (outer wall speed)
``travel_speed``                 process preset
``fan_speed``                    filament preset (maximum fan speed)
``nozzle_temperature``           filament preset
``bed_temperature``              filament preset, for the bed type
``filament_diameter``            filament preset
``extrusion_multiplier``         filament preset (flow ratio)
``retraction``                   ``false``
``retraction_distance``          filament or printer preset
``unretraction_distance``        ``retraction_distance``
``z_hop``                        ``false``
``z_hop_distance``               filament or printer preset
``retraction_minimum_travel``    printer preset (e.g. 1 mm); shorter travels are made without
                                 retraction and z hop
===============================  =================================================================

The nozzle diameter and the bed size come from the printer. Only values are taken from the
presets, not slicer rules such as first layer speeds or cooling by layer time, so a value
set on a Path is always used as it is.

Settings of a Path
^^^^^^^^^^^^^^^^^^

A Path overrides the settings for itself only, with keyword arguments or attributes:

.. code-block:: python

    wall = gc.Path(x, y, z, print_speed=30)
    wall.fan_speed = 50

- ``print_speed`` and ``extrusion_multiplier`` also take one value per point (an array as
  long as ``x``): the segment from point i to point i+1 uses value i.
- The line is as wide as the nozzle; make it wider or narrower with ``extrusion_multiplier``.
  A Path's value replaces the filament preset's flow ratio.
- ``retraction``, ``z_hop``, ``travel_speed`` and ``travel_path`` apply to the travel after the Path.
  ``travel_path`` is a ``gc.Travel(x, y, z)``: the points the travel goes through, without
  printing, before the start of the next Path. Its heights are used as they are (no z hop).
- A misspelled setting name or an invalid value is an error.
- ``nozzle_diameter``, ``filament_diameter`` and ``origin`` are the same for the whole object
  and cannot be set on a Path.
