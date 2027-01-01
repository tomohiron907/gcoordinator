API reference
=============

Everything is used as ``import gcoordinator as gc``: ``gc.Path``, ``gc.GCode``, ...

.. automodule:: gcoordinator

Paths
-----

.. autoclass:: gcoordinator.Path
   :members: coords, start, end, center, SETTINGS

.. autoclass:: gcoordinator.Travel

.. autofunction:: gcoordinator.sort_paths

Infill
------

.. autoclass:: gcoordinator.Infill
   :members: line, grid, triangle, gyroid, schwartz_p, implicit

Transform
---------

.. autoclass:: gcoordinator.Transform
   :members: move, rotate, scale, offset

G-code
------

.. autoclass:: gcoordinator.GCode
   :members: save, to_string, report, layer_thickness, path_settings

.. autoexception:: gcoordinator.PrintableAreaError

Images and preview
------------------

.. autofunction:: gcoordinator.save_image

.. autofunction:: gcoordinator.render

.. autoexception:: gcoordinator.RenderError

.. autofunction:: gcoordinator.preview

Settings
--------

.. autoclass:: gcoordinator.Settings
   :members: load, save, updated, get, to_dict

.. autofunction:: gcoordinator.resolve_settings

.. autoclass:: gcoordinator.settings.ResolvedSettings
   :members: show

.. autofunction:: gcoordinator.show_settings

.. autofunction:: gcoordinator.list_bed_types

.. autoexception:: gcoordinator.SettingsError

Printers and filaments
----------------------

.. autofunction:: gcoordinator.list_machines

.. autofunction:: gcoordinator.list_vendors

.. autofunction:: gcoordinator.list_filaments

.. autofunction:: gcoordinator.show_machine_gcode

.. autofunction:: gcoordinator.machines.override_dir

.. autoexception:: gcoordinator.MachineProfileError

The guide
---------

.. autofunction:: gcoordinator.guide
