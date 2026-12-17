Print settings
==============

Where the values come from
--------------------------

You do not have to set temperatures and speeds: gcoordinator takes them from the presets of your
printer and filament (`OrcaSlicer <https://github.com/SoftFever/OrcaSlicer>`_ profiles). You only
give the values you want to change. Each value is resolved in this order, later winning:

1. gcoordinator's built-in defaults
2. the OrcaSlicer presets of the printer, the filament and the process
3. your settings (for the whole object)
4. the settings of a Path (for that Path only)

Settings for the whole object
-----------------------------

Pass them to :class:`~gcoordinator.GCode` as a :class:`~gcoordinator.Settings`, a dict, or a
settings file:

.. code-block:: python

    import numpy as np
    import gcoordinator as gc

    t = np.linspace(0, 2 * np.pi, 100)
    paths = [gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, (k + 1) * 0.2)) for k in range(20)]

    settings = gc.Settings(machine="Bambu Lab A1 mini 0.4 nozzle",
                           filament="Bambu PETG Basic", nozzle_temperature=245)
    gcode = gc.GCode(paths, settings)

A settings file is a JSON file with the same names; it holds only the values to change:

.. code-block:: JSON

    {
        "machine": "Bambu Lab A1 mini 0.4 nozzle",
        "filament": "Bambu PETG Basic",
        "bed_type": "Cool Plate",
        "nozzle_temperature": 245,
        "print_speed": 60
    }

.. code-block:: python

    settings = gc.Settings.load("settings.json")
    gcode = gc.GCode(paths, settings)
    gc.show_settings(settings)    # every value in effect and where it came from

``machine``, ``filament`` and ``bed_type`` can also be given directly:
``gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle", filament="Bambu PETG Basic")``.

The settings
------------

Units are mm, mm/s and °C; ``fan_speed`` is in percent.

===============================  =================================================================
Setting                          Default
===============================  =================================================================
``machine``                      (required) ``gc.list_machines(search="...")``
``filament``                     the printer's default; ``gc.list_filaments(machine)``
``bed_type``                     the printer's default; ``gc.list_bed_types()``
``origin``                       ``[x, y]``: where the object's (0, 0) is on the bed; the bed center
``layer_height``                 process preset (e.g. 0.2)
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
presets, not slicer rules such as slower first layers or cooling by layer time: a value set on a
Path is always used as it is.

``layer_height`` is used to compute how much filament to extrude: the layers must be that far apart.
A speed above 1000 mm/s gives a warning, as it is probably a G-code feed rate (mm/min) by mistake.

Settings of a Path
------------------

A Path can override the settings for itself, with keyword arguments or attributes:

.. code-block:: python

    first = paths[0]
    first.extrusion_multiplier = 1.2     # a bit more filament on the first layer
    first.print_speed = 20

    wall = gc.Path(10 * np.cos(t), 10 * np.sin(t), np.full_like(t, 4.2), print_speed=30, fan_speed=50)

A setting the Path does not give reads ``None``; setting it to ``None`` removes it, so the object's
value applies again. ``gcode.path_settings(path)`` gives every value in effect for a Path.

- ``print_speed``, ``extrusion_multiplier`` and ``layer_height`` also take one value per point (an
  array as long as ``x``): the segment from point i to point i + 1 uses value i.
- The line is as wide as the nozzle; make it wider or narrower with ``extrusion_multiplier``
  (1.5: 50 % more). A Path's value replaces the filament preset's flow ratio.
- ``retraction``, ``z_hop``, ``travel_speed`` and ``travel_path`` apply to the travel after the
  Path (see :doc:`travel`).
- ``nozzle_diameter``, ``filament_diameter`` and ``origin`` are the same for the whole object and
  cannot be set on a Path.

A misspelled name or an invalid value is an error that says what is wrong:

.. code-block:: python

    try:
        wall.print_sped = 30
    except AttributeError as e:
        print(e)     # unknown Path setting 'print_sped' (did you mean 'print_speed'?) ...
