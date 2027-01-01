# gcoordinator

**English** · [日本語](https://github.com/tomohiron907/gcoordinator/blob/main/README.ja.md)

**Write the path of the nozzle. Print shapes no slicer would draw.**

![Five printed vessels with woven and rippled walls, side by side on black](https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/hero.jpg)

These are photographs of real prints, set side by side. None of them started as a 3D model, and none went through a slicer.
Each one is a Python script that says where the nozzle goes: a circle with a wave on it, and the wave
shifted a little on the next layer. The crossing lines do the weaving.

gcoordinator turns those coordinates into G-code for your printer.

## One cup, twenty lines

<table>
<tr>
<td width="50%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/cup-printing.gif" alt="The nozzle laying down the woven, bumpy wall of the cup, layer by layer"></td>
<td width="50%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/woven-cup-photo.jpg" alt="The printed cup, white on black"></td>
</tr>
<tr>
<td align="center">The script below, line by line</td>
<td align="center">A printed cup</td>
</tr>
</table>

```python
import numpy as np
import gcoordinator as gc

a = np.linspace(0, 2 * np.pi, 1200)                         # once around
paths = []
for k in range(88):                                         # layer by layer
    r = 27 + 9 * np.sin(np.pi / 2 * min(k / 20, 1))         # a round foot that opens into the wall
    if k >= 8:
        bumps = 4 * np.sin((k - 8) / 5) * np.sin(6 * a)     # slow waves, up and around: the shape
        weave = np.sin(72 * a + np.pi * k)                  # fast ones, flipped every layer: the weave
        r = r + bumps + weave
    wall = gc.Path(r * np.cos(a), r * np.sin(a), np.full(1200, k + 1.0))
    paths.append(wall)
    if k < 2:
        paths.append(gc.Infill.line(wall, spacing=0.8, angle=k * np.pi / 2))      # the floor

gcode = gc.GCode(paths, {"machine": "Bambu Lab A1 mini 0.8 nozzle",
                         "layer_height": 1.0, "print_speed": 20})
gc.preview(gcode)                                           # turn it around in your browser
gcode.save("cup.gcode")                                     # and print it
```

That is the whole program. The cup is 9 cm tall and takes about 32 minutes and 37 g of PLA.

### Now change one line

Replace `bumps`, run it again, and you have another cup.

<table>
<tr>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/cup-twist.jpg" alt="The cup with five lobes that twist as they rise"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/cup-belly.jpg" alt="The cup with a round belly"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/cup-flower.jpg" alt="The cup opening into six petals"></td>
</tr>
<tr>
<td align="center">Twist it<br><code>5 * np.sin((k - 8) / 52) * np.sin(5 * a + k / 12)</code></td>
<td align="center">Give it a belly<br><code>9 * np.sin((k - 8) / 26)</code></td>
<td align="center">Let it bloom<br><code>10 * ((k - 8) / 80) ** 2 * np.sin(6 * a)</code></td>
</tr>
</table>

## What will you make?

If you can compute a curve, you can print it. More photographs, each with a script to start from:

<table>
<tr>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/lamp.jpg" alt="A glowing pendant lamp with a finely ribbed round shade"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/light-cup.jpg" alt="A cup whose swaying ribs let the light through"></td>
<td width="33%"><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/ripples.jpg" alt="A square panel with a rippling surface of thin fins"></td>
</tr>
<tr>
<td align="center"><b>A lamp</b><br>A sphere with 100 fine ribs that turn as it rises<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/lamp_shade.py">script</a></td>
<td align="center"><b>A cup that holds light</b><br>Ribs that sway like a curtain<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/twist_cup.py">script</a></td>
<td align="center"><b>Still water</b><br>Ripples printed standing up<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/ripples_wall.py">script</a></td>
</tr>
<tr>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/envelope.jpg" alt="Straight printed threads forming a curved surface, like string art"></td>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/lissajous.jpg" alt="A white panel with a five by five table of black Lissajous curves"></td>
<td><img src="https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/gyroid.jpg" alt="A tray filled with an open gyroid surface"></td>
</tr>
<tr>
<td align="center"><b>String art</b><br>Every thread is straight; the curve is their edge<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/envelope_line.py">script</a></td>
<td align="center"><b>Mathematics for the wall</b><br>A table of Lissajous curves<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/Lissajous_curve_table.py">script</a></td>
<td align="center"><b>Infill as the object</b><br>A gyroid with nothing to hide it<br><a href="https://github.com/tomohiron907/G-coordinator/blob/main/examples/gyroid_infill.py">script</a></td>
</tr>
</table>

There are [more scripts](https://github.com/tomohiron907/G-coordinator/tree/main/examples) to start from:
mazes, Koch and Hilbert curves, boxes with lids, tissue cases.

## Start

You need Python 3.10 or later. With [uv](https://docs.astral.sh/uv/):

```bash
uv init my-prints
cd my-prints
uv add gcoordinator
```

or `pip install gcoordinator`. Paste the cup into `cup.py`, put your own printer's name in it, and run it:

```bash
uv run cup.py
```

The preview opens in your browser. Run the script again and the same tab shows the new shape.

![The cup in the browser viewer](https://raw.githubusercontent.com/tomohiron907/gcoordinator/main/.github/images/viewer.jpg)

## From the script to your printer

**Your printer is probably in the list.** Start and end G-code, bed size, temperatures and speeds come from
the [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) profiles of 1,200 printer and nozzle combinations.
Find the name with `gc.list_machines(search="a1 mini")`, or
[describe your own printer](https://gcoordinator.readthedocs.io/en/latest/tutorials/tutorial_5.html).

**It is checked before it prints.** A point outside the bed stops the export. The report tells you the size,
time and filament, and warns about lines hanging in the air, collisions, and layers too thick or too thin:

```bash
uv run python -m gcoordinator check cup.py
```

**See it finished before you start.** Optional, with Blender behind the scenes: a picture of your print, every line of it,
in the color of your filament. The first command is needed once (it downloads about 400 MB).

```bash
uv run python -m gcoordinator render --setup
uv run python -m gcoordinator render cup.py --color "#2F6DB5"
```

**Bambu Lab printers can get it wirelessly.** Give the file this ending and send it with Bambu Connect:

```python
gcode.save("cup.gcode.3mf")
```

## Or just say what you want

[**VibePrinting**](https://github.com/tomohiron907/VibePrinting) is a Claude Code skill that writes gcoordinator
scripts with you: describe a shape, look at it in 3D, say what to change.

For any other coding agent, the whole API fits on one page that comes with the package. Add this to your project's
`AGENTS.md` or `CLAUDE.md`:

```
Before writing code with gcoordinator, run `python -m gcoordinator guide` and follow it.
After changing a script, run `python -m gcoordinator check script.py --images check/`,
read the report and look at the images before printing.
```

## The pieces

| Write | To |
|---|---|
| `gc.Path(x, y, z)` | A line the nozzle prints, in mm. (0, 0) is the center of the bed. Settings such as `print_speed`, `fan_speed` or `extrusion_multiplier` can be given to each Path, and some to each point |
| `gc.Infill` | Fill a closed Path: `gyroid`, `schwartz_p`, `line`, `grid`, `triangle`, or your own f(x, y, z) = 0 with `implicit` |
| `gc.Transform` | `move`, `rotate`, `scale` and `offset` Paths |
| `gc.Travel` | Choose the route the nozzle takes between two Paths |
| `gc.GCode(paths, machine=...)` | Turn Paths into G-code: `save()`, `report()` |
| `gc.preview(paths)` | See them in 3D |
| `gc.save_image(paths, "cup.png")` | Draw them into an image |
| `gc.render(paths, "cup.png")` | Picture the finished print (optional, with Blender) |

Layers do not have to be flat, either: z is yours at every point
([non-planar printing](https://gcoordinator.readthedocs.io/en/latest/tutorials/non_planar.html)).

**[Read the documentation](https://gcoordinator.readthedocs.io/en/latest/)** for tutorials, every setting and
the API reference. Coming from 0.x? See the
[migration guide](https://gcoordinator.readthedocs.io/en/latest/guides/migration.html).

## The family

- **gcoordinator**: this library, the core of the others
- [G-coordinator](https://github.com/tomohiron907/G-coordinator): a desktop app for macOS and Windows, with an editor and a 3D view
- [gcoordinator for VS Code](https://github.com/tomohiron907/gcoordinator-extension): a live preview beside your script
- [VibePrinting](https://github.com/tomohiron907/VibePrinting): design prints by talking with a coding agent

## License

[MIT](https://github.com/tomohiron907/gcoordinator/blob/main/LICENSE)
