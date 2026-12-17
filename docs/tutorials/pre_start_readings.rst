What G-code is
==============

Before using gcoordinator, let's take a moment to review what G-code is.
The image below shows G-code opened in Repetier.

.. image:: ../_static/reptier.png
   :alt: G-code in Repetier

It consists mostly of lines like ``G1 F800 X114.97987 Y105.63424 Z2.00000 E0.00589``, repeated
many times. This line moves the nozzle from where it is to X114.97987 Y105.63424 Z2.00000 at a feed
rate of 800 mm/min, pushing 0.00589 mm of filament into the nozzle on the way.

So G-code controls five things: the three coordinates (x, y, z), the speed and the extrusion.
gcoordinator computes the extrusion from the length of each move and the layer height, and takes
the speeds from your printer's presets (you can set both yourself). What is left to you is the
interesting part: **where the nozzle goes**.

gcoordinator writes speeds in mm/s (the G-code uses mm/min) and puts the origin (0, 0) at the
center of the bed, so a shape centered on (0, 0) is printed in the middle of the bed.
