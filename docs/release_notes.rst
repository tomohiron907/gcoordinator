Release Notes
=============

gcoordinator ver1.2.0 (2027-01-01)
----------------------------------

- ``gc.render(paths, "vase.png")`` and ``python -m gcoordinator render vase.py`` make a picture of what the
  print will look like, with Blender: every line in plastic, on black (``photo``), on a light table
  (``studio``) or lit from inside (``lamp``), in the filament's color. The lines are as wide as the
  printer's nozzle and settings make them. It is optional: run
  ``python -m gcoordinator render --setup`` once, which downloads Blender's Python package (bpy, GPL; about
  400 MB) into a separate Python, or install ``gcoordinator[render]`` with Python 3.13. gcoordinator itself
  stays MIT, and does not load or include bpy.

gcoordinator ver1.1.1 (2026-12-29)
----------------------------------

- ``gc.preview()`` shows the paths in the browser by default, also when the gcoordinator VS Code
  extension runs (they went to the extension before). To show them in VS Code, set the environment
  variable ``GCOORDINATOR_PREVIEW=vscode``, or ``auto`` for the old behavior: the extension when it
  runs, else the browser. The extension's "Start Preview" needs version 0.2.0 or later, which sets
  this itself. Nothing changes in the G-coordinator app.
- The browser preview can be opened from another device on your own network (for example a
  phone over Tailscale): set ``GCOORDINATOR_VIEWER_ALLOWED_HOSTS`` to the ``host:port`` you
  reach it by (comma-separated for several; only the host name on the standard ports 80 and 443)
  before the viewer starts. The viewer still binds to 127.0.0.1 only, so pair it with a proxy
  such as ``tailscale serve``.

gcoordinator ver1.1.0 (2026-12-28)
----------------------------------

- Selecting paths in the 3D preview: click a path to select it (Shift, Ctrl or Cmd + click
  adds or removes one; Esc or a click beside the paths clears the selection). The selected paths
  are orange, and ``python -m gcoordinator selection`` prints them (``--json`` for JSON): each
  path's index in the shown list, points, length, start, end and extent. A person can point at
  paths instead of describing them ("the third line from the right in layer 5"). Showing the
  print again clears the selection. In the browser viewer and in the VS Code preview (with the
  gcoordinator extension's next release); the command reads the one used last. Not in the
  desktop app.
- Coloring the 3D preview by speed or extrusion: the paths are white as before, and the viewer's
  "Color" menu colors each move by its speed (``print_speed``, mm/s: the G-code's F / 60) or its
  extrusion (mm of filament per mm of path: E over the move's length), from blue (lowest) to red
  (highest), with a legend. The values are known when a GCode is shown: ``gc.preview(gcode)``,
  or ``python -m gcoordinator view script.py``, which now shows the GCode the script makes of the
  paths it previews. ``python -m gcoordinator selection`` gives each selected path's speed and
  extrusion too.

gcoordinator ver1.0.2 (2026-12-21)
----------------------------------

- A printer whose profile names no bed type (most printers that are not Bambu Lab's: Prusa,
  Voron, ...) printed on a Cool Plate by default, so the bed temperature was the filament's
  Cool Plate value (35 °C for many PLA presets). The default is now the one OrcaSlicer chooses:
  a High Temp Plate, and a Cool Plate only for Bambu Lab's X1, X1 Carbon and X1E.

gcoordinator ver1.0.1 (2026-12-21)
----------------------------------

- ``gc.save_image()`` draws the lines as the 3D preview does: each line a tube with a diamond
  cross-section, flat shaded under the preview's lights, so every layer shows as its own line
  (the lines were smoothed into one surface before). The ``"iso"`` view looks from where the
  preview starts, and the default colors are the preview's: white lines on dark grey
  (``color="#F2754E", background="#FFFFFF"`` for the old ones). The preview images in a
  ``.gcode.3mf`` file are drawn the same way.
- ``gcode.layer_thickness()`` and ``gcode.report()``: a wall sloping in by more than about a
  third of the nozzle per layer was measured, at some points, against a much older layer at the
  same place instead of the layer it rests on. ``layer_thickness()`` gave a few points far too
  thick (setting them as ``layer_height`` over-extruded there), and ``report()`` could warn about
  them.

gcoordinator ver1.0.0 (2026-12-18)
----------------------------------

A cleanup of the whole library: simpler, stricter, and easier to use from code written by
AI assistants (``gc.guide()`` or ``python -m gcoordinator guide`` prints a one-page guide).
This release is not compatible with earlier ones.
Code written for 0.x that uses a removed or changed name (``PathList``, ``gc.load_settings``,
``segment_print_speed``, ``gcode.start_gcode(file)``, a 0.x settings file, ...) fails with an
error that says what replaces it.

Printer and settings

- The printer is required: ``gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")``.
  The start/end G-code, bed size and nozzle diameter come from the printer's OrcaSlicer profile,
  and the default temperatures, speeds, fan, retraction and flow from its filament and process
  presets. ``filament="Bambu PETG Basic"`` and ``bed_type="Cool Plate"`` choose the filament and the bed.
- Settings are passed explicitly: ``gc.GCode(paths, gc.Settings.load("settings.json"))``.
  The settings file is flat and holds only the values to change from the presets.
  ``gc.load_settings()``, the ``.temp_config.json`` file and the old settings format are gone.
- Units: speeds in mm/s (were mm/min), ``fan_speed`` in percent (was 0-255).
- ``gc.show_settings()`` lists the values in effect and where each came from;
  ``gc.list_filaments(machine)`` and ``gc.list_bed_types()`` list the choices.
- Printers OrcaSlicer does not know, or modified ones, are defined with ``machine.json``.

Paths

- Settings of a Path are checked: a misspelled name (``print_sped``) or an invalid value is an
  error, for keyword arguments and attribute assignment alike.
- ``print_speed`` and ``extrusion_multiplier`` take a number or one value per point
  (replacing ``segment_print_speed`` / ``segment_extrusion_multiplier``).
- ``nozzle_diameter``, ``filament_diameter`` and the origin are no longer Path settings: they are
  the same for the whole object. Change the line width with ``extrusion_multiplier``.
- ``coords``, ``start``, ``end`` and ``center`` follow ``x``, ``y``, ``z`` when they change.
- ``PathList`` is removed: use plain (nested) lists. ``gc.sort_paths(paths)`` orders Paths to
  shorten travels. The recommended name of the list of everything to print is ``paths``.
- The travel after a Path takes all its settings (``retraction``, ``z_hop``, ``travel_path`` and
  now ``travel_speed``) from that Path.

Infill and Transform

- The infill boundary is a Path or a list of Paths; inner paths are holes (even-odd rule).
  Infill methods return a sorted list of Paths and take Path settings as keyword arguments
  (``gc.Infill.grid(wall, spacing=2, print_speed=60)``).
- ``Transform.move`` / ``rotate`` / ``scale`` / ``offset`` take a Path or a list of Paths and keep
  the settings of each Path. ``move`` only translates; ``rotate(paths, angle, center)`` turns
  counterclockwise around ``center``. Removed: ``stretch``, ``rotate_xy``, ``move_path``,
  ``move_pathlist`` and the roll/pitch/yaw arguments of ``move``.
- ``Transform.offset(paths, distance)``: a closed path now grows with a positive distance whichever
  way its points go (it shrank when they went clockwise). Code that offset a clockwise path by a
  negative distance to grow it must now use a positive one.
- Removed: ``gyroid_infill`` / ``line_infill`` (use ``gc.Infill.gyroid`` / ``gc.Infill.line``) and
  ``gui_export`` (use ``gc.preview``).

G-code

- Travels between paths are absolute ``G0`` moves (no more ``G91``/``G90`` switching).
- X, Y, Z and F values equal to those of the line before are left out, and coordinates are
  written to 1 µm: the G-code is about 40% smaller.
- ``gcode.to_string()`` returns the G-code. The start/end G-code is replaced with the
  ``start_gcode=`` / ``end_gcode=`` arguments (G-code text) instead of the ``start_gcode()`` /
  ``end_gcode()`` methods (file paths).
- ``GCode`` does not modify the Paths given to it, so the same Paths can be exported for
  several printers or settings.
- The heating at the start uses the first path's temperatures, and a path with another
  temperature or fan speed is followed by the next path's value.
- ``gcode.save("object.gcode.3mf")`` writes a Bambu Lab print file (Bambu Lab printers), to
  send with Bambu Connect; the printer shows the layer number, progress and time left.
- ``gc.Travel(x, y, z)``: the route of a travel, set as a Path's ``travel_path`` (a tuple
  ``(x, y, z)`` still works). The heights of a travel_path are used as they are: no z hop is
  added. ``Transform.move/rotate/scale`` take a Travel and move a Path's travel_path with it.
- Renamed (the 0.x names still work, with a FutureWarning): ``infill_distance`` is now ``spacing``,
  ``value`` (gyroid, schwartz_p) is ``iso_level``, ``Infill.custom_implicit(equation_fn, resolution)``
  is ``Infill.implicit(f, grid_step)``, and ``Path.start_coord`` / ``end_coord`` are ``start`` / ``end``.
- Infill lines are printed in alternating directions (``gc.sort_paths(paths, allow_reverse=True)``),
  so the travels between them are short.
- ``retraction_minimum_travel``: travels shorter than this (default: the printer's, e.g. 1 mm)
  are made without retraction and z hop, so retraction can be turned on for the whole object.
- Safety check: when a point of a path or of a travel is outside the printer's printable area,
  at or below Z 0, or above its printable height, ``gc.PrintableAreaError`` is raised and no
  G-code is written.
- ``layer_height`` also takes one value per point, like ``print_speed``: the thickness of each part
  of a line, for layers that are not flat or not evenly spaced (non-planar printing).
- ``gcode.report()`` returns what would be printed, without writing it: size, layers, time,
  filament, and the problems found (``errors``, ``warnings``), as a JSON-ready dict.
  Every line is measured against what is printed before it (flat layers or not): a line that would
  hit the print, that is printed in the air, or whose distance to what is under it does not match
  its ``layer_height`` is reported. ``gcode.layer_thickness()`` gives the measured thickness.
- ``gc.save_image(paths, "check.png", view="iso")`` writes a PNG of the lines without a viewer
  (views ``top``, ``front``, ``side`` with a grid in mm; ``z_range=(low, high)`` for some heights only).
- ``gc.preview(paths)`` shows the paths in the browser when neither the G-coordinator app nor the
  VS Code extension is open: a local viewer (the extension's, three.js included) opens a tab, and
  running the script again updates it. ``python -m gcoordinator view script.py`` shows a script;
  ``GCOORDINATOR_PREVIEW=browser|vscode|none`` chooses the destination. ``gc.preview()`` also takes a
  GCode.
- ``python -m gcoordinator check script.py`` runs a script and prints the report of every GCode it
  makes (``--json``, ``--images DIR``); the exit status is 1 on errors.
- The multi-axis kinematics (NozzleTilt, BedTiltBC, BedRotate) have been removed.

Package

- Python 3.10 or later; numpy is no longer pinned to 1.26.2 (numpy 2 works).
- Module names: ``path``, ``transform``, ``infill``, ``gcode`` (were ``path_generator``,
  ``path_transformer``, ``infill_generator``, ``gcode_generator``).


gcoordinator ver0.0.24
----------------------

The two preview entry points, ``gui_export()`` and ``preview()``, have been unified.

- ``preview()`` is now the canonical name. It decides where to send the result automatically,
  so the same code previews correctly on both the G-coordinator app and the gcoordinator
  VSCode extension.
- ``gui_export()`` is kept permanently as an alias of ``preview()``.
  Existing code does not need to be changed, and it now works with the VSCode extension too.

.. code-block:: python

    gc.preview(full_object)     # recommended
    gc.gui_export(full_object)  # still works, identical behavior

.. warning::

    The legacy fallback that wrote ``buffer/full_object.pickle`` when no frontend was detected
    has been removed. The PyQt-based G-coordinator (ver2 series and the ver3 PyQt builds) is no
    longer supported. Please use the current G-coordinator app or the VSCode extension.

Also fixed: previewing an empty ``full_object`` no longer skips writing the preview data,
which used to make the app report "No gc.gui_export() or gc.preview() call detected."

G-coordinator ver3.0.0
----------------------

.. note::
    
    This version is a major update from ver2.0.0. 
    Due to the lack of backward compatibility with version 2, some adjustments are necessary for the modeling code created in version 2 to work with version 3.

The internal G-code generation process has been standardized to the gcoordinator library version 0.0.14. 
As a result, some aspects of the fabrication code processing have been modified. 

In G-coordinator ver2, the code for shaping was written inside a function called object_modeling(). 
In ver3, that restriction has been removed, and now shaping can be done through the execution of pure Python code. 

By passing the list of path objects, full_object, to the gui_export() function, you can preview and export G-code within the application.

.. raw:: html

   <div style="display: flex; justify-content: space-between;">

.. code-block:: python

    # ver2 series code
    import numpy as np
    import print_settings 
    from path_generator import *
    from infill_generator import *

    def object_modeling():
        full_object=[]
        for height in range(100):
            arg = np.linspace(0, 2*np.pi, 100)
            x = 10 * np.cos(arg)
            y = 10 * np.sin(arg)
            z = np.full_like(arg, (height+1) * 0.2)
            wall = Path(x, y, z)
            full_object.append(wall)
            
        return full_object

.. code-block:: python

    # ver3 series code
    import numpy as np
    import gcoordinator as gc

    full_object = []
    for height in range(100):
        arg = np.linspace(0, 2*np.pi, 100)
        x = 10 * np.cos(arg)
        y = 10 * np.sin(arg)
        z = np.full_like(arg, (height+1) * 0.2)
        wall = gc.Path(x, y, z)
        full_object.append(wall)

    gc.gui_export(full_object)


.. raw:: html

   </div>



Furthermore, there have been slight changes in the way functions like Path(), Transform class, and gyroid_infill() are called.
To avoid namespace pollution, it is recommended to access objects from the gcoordinator library by calling them through the gc alias.


.. raw:: html

   <div style="display: flex; justify-content: space-between;">

.. code-block:: python

    # ver2 series code
    from path_generator import *
    from infill_generator import *

    wall = Path(x, y, z)
    outer_wall = Transform.offset(wall, 0.4)
    infill = gyroid_infill(wall, infill_distance=2)

.. code-block:: python

    # ver3 series code
    import gcoordinator as gc


    wall = gc.Path(x, y, z)
    outer_wall = gc.Transform.offset(wall, 0.4)
    infill = gc.gyroid_infill(wall, infill_distance=2)


.. raw:: html

   </div>


In version 3, code refactoring was performed to streamline the complexity of the code, 
leading to certain functions being restricted or deprecated. 
Specifically:

- Functionality to access parameter tree values in the editor
- The print() function in the editor
- The Transform.fill() function

These features are not included in ver3.0.0; however, we plan to reintroduce them in a more improved form through future updates.