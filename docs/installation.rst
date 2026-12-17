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

To see the paths in 3D while you write them, call ``gc.preview(paths)`` with the G-coordinator
app or the gcoordinator VS Code extension open, or draw images with ``gc.save_image()`` (no viewer
needed).

G-coordinator (desktop app)
---------------------------

The desktop app is available for macOS (.app) and Windows (.exe):
https://github.com/tomohiron907/G-coordinator/releases. See :doc:`guides/gui`.
