Release Notes
=============

gcoordinator ver1.0.0 (unreleased)
----------------------------------

The printer is now required, and the print settings come from its presets.
This release is not compatible with earlier ones.

- ``gc.GCode(full_object, machine="Bambu Lab A1 mini 0.4 nozzle")``: the start/end G-code,
  bed size and nozzle diameter come from the printer's OrcaSlicer profile, and the default
  temperatures, speeds, fan, retraction and flow from its filament and process presets.
  ``filament="Bambu PETG Basic"`` and ``bed_type="Cool Plate"`` choose the filament and the bed.
- Settings are passed explicitly: ``gc.GCode(full_object, gc.Settings.load("settings.json"))``.
  ``gc.load_settings()`` and the ``.temp_config.json`` file are gone.
- The settings file is flat and holds only the values to change from the presets.
  Convert an old file with ``gc.Settings.from_legacy("old.json").save("settings.json")``.
- Units: speeds in mm/s (were mm/min), ``fan_speed`` in percent (was 0-255).
- ``gc.show_settings()`` lists the values in effect and where each came from;
  ``gc.list_filaments(machine)`` and ``gc.list_bed_types()`` list the choices.
- Printers OrcaSlicer does not know, or modified ones, are defined with ``machine.json``
  (see the Start, End G-code tutorial).
- ``GCode`` no longer modifies the Paths given to it, so the same Paths can be exported for
  several printers or settings.
- Fixed: after a path with another temperature or fan speed, the next path's value is set again.
- The heating at the start uses the first path's temperatures.
- The multi-axis kinematics (NozzleTilt, BedTiltBC, BedRotate) have been removed.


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