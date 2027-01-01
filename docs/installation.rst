Installation
============

gcoordinator (Python library)
-----------------------------

gcoordinator needs Python 3.10 or later. We recommend setting up a project with
`uv <https://docs.astral.sh/uv/>`_:

.. code-block:: bash

   uv init my-prints
   cd my-prints
   uv add gcoordinator
   uv run main.py

or install it with pip:

.. code-block:: bash

   pip install gcoordinator

The printer profiles are downloaded from OrcaSlicer the first time a printer is used, and cached
(an index of every printer and filament comes with the package).

To see the paths in 3D while you write them, call ``gc.preview(paths)``: it shows them in your
browser, or in the G-coordinator app when the script runs there. To show them in the gcoordinator
VS Code extension, set the environment variable ``GCOORDINATOR_PREVIEW=vscode``.
``gc.save_image()`` draws them into image files.

Pictures of the finished print (optional)
-----------------------------------------

``gc.render()`` and ``python -m gcoordinator render`` make a picture of what the print will look like,
with Blender. Set it up once:

.. code-block:: bash

   python -m gcoordinator render --setup

This downloads Blender's Python package, bpy (about 400 MB, 1 GB on disk), into a separate Python in
gcoordinator's cache directory, so it works with every Python version gcoordinator runs on and leaves your
project as it is. The Blender application is not needed. With Python 3.13 you can install it into your project
instead: ``pip install "gcoordinator[render]"``. There is no bpy for Intel Macs, nor for Linux on ARM.

bpy is licensed under the GPL. It is not part of gcoordinator (MIT), and runs in a process of its own. The pictures
you make are yours.

G-coordinator (desktop app)
---------------------------

The desktop app is available for macOS (.app) and Windows (.exe):
https://github.com/tomohiron907/G-coordinator/releases. See :doc:`guides/gui`.
