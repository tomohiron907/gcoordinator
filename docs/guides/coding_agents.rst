Using gcoordinator with coding agents
=====================================

gcoordinator is made to be written by AI coding agents (Claude Code, Codex, Cursor, ...) as well as
by people: describe what you want to print, and the agent writes the script, checks it and fixes it.

The guide
---------

The whole API, its rules and the common mistakes fit in one page that comes with the package, so an
agent writes correct code without reading the source:

.. code-block:: bash

    python -m gcoordinator guide

(``gc.guide()`` prints it too; it is also published as `/llms.txt <../llms.txt>`_.) To have an agent
use it, add these lines to your project's ``AGENTS.md`` or ``CLAUDE.md``:

.. code-block:: text

    Before writing code with gcoordinator, run `python -m gcoordinator guide` and follow it.
    After changing a script, run `python -m gcoordinator check script.py --images check/`,
    read the report and look at the images before printing.

The loop
--------

An agent cannot see the print, so it checks its work with the tools of :doc:`../tutorials/checking`:

1. write a script that builds the Paths and a ``gc.GCode(paths, machine=...)``;
2. run ``python -m gcoordinator check script.py --images check/``: the size, layers, time,
   errors and warnings, and iso / top / front images;
3. compare the size with the one asked for, read every warning, and look at the images;
4. show it to the person: ``python -m gcoordinator view script.py`` opens it in 3D in their browser
   (or updates the open tab), where they can turn it and go through it layer by layer, and click
   the paths they mean; ``python -m gcoordinator selection`` tells the agent which paths they
   clicked (each by its index in the shown list);
5. fix the script and repeat; write the G-code only when it is right.

``--json`` gives the report as JSON for tools; its ``schema`` field is the version of the format.

Errors written for agents
-------------------------

Mistakes raise errors that say what to change, so the agent can fix them without help: a misspelled
setting suggests the right name, an unknown printer the closest names, a point off the bed gives the
point and the bed's limits, and names of gcoordinator 0.x (which agents may have seen in older code)
say what replaced them.
