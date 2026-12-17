Moving from gcoordinator 0.x
============================

gcoordinator 1.0 cleans up the whole library and is not compatible with 0.x. Code written for 0.x
that uses a removed or changed name fails with an error that says what replaces it, and the names
that were only renamed still work, with a warning. :doc:`../release_notes` lists every change.

The main changes
----------------

- **The printer is required**: ``gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")``. The
  start/end G-code and the default settings come from the printer's OrcaSlicer profile.
- **Settings are passed explicitly**: ``gc.GCode(paths, gc.Settings.load("settings.json"))``.
  ``gc.load_settings()`` and the ``.temp_config.json`` file are gone, and the settings file is flat:
  it holds only the values to change.
- **Units**: speeds in mm/s (were mm/min), ``fan_speed`` in percent (was 0-255).
- **No PathList**: use plain lists of Paths; to set a value on many Paths, loop over them.
- **Start/end G-code** come from the printer; ``start_gcode=`` / ``end_gcode=`` take G-code text.
- **Module names**: ``path``, ``transform``, ``infill``, ``gcode`` (were ``path_generator``, ...).

Renamed (the old names still work and warn)
-------------------------------------------

.. list-table::
   :header-rows: 1

   * - 0.x
     - 1.0
   * - ``Infill.gyroid(..., infill_distance=)``
     - ``spacing=`` (all patterns)
   * - ``Infill.gyroid(..., value=)``
     - ``iso_level=``
   * - ``Infill.custom_implicit(equation_fn, resolution=)``
     - ``Infill.implicit(f, grid_step=)``
   * - ``path.start_coord`` / ``path.end_coord``
     - ``path.start`` / ``path.end``

Changed behavior
----------------

- ``Transform.offset`` grows a closed Path with a positive distance whichever way its points go
  (a clockwise Path used to shrink). Code that offset a clockwise Path by a negative distance to
  grow it must now use a positive one.
- Travels are absolute ``G0`` moves, and unchanged X/Y/Z/F values are left out of the G-code.
- No G-code is written when the print does not fit the printer (``gc.PrintableAreaError``).
